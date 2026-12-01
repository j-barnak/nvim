I always got fascinated by heap memory. Questions such as

> How heap memory is obtained from kernel?  
> How efficiently memory is managed?  
> Is it managed by kernel or by library or by application itself?  
> Can heap memory be exploited?

were in my mind for quite some time. But only recently I got time to understand about it. So here I would like to share my fascination turned knowledge!! Out there in the wild, many memory allocators are available:

- dlmalloc – General purpose allocator
- ptmalloc2 – glibc
- jemalloc – FreeBSD and Firefox
- tcmalloc – Google
- libumem – Solaris
- …

Every memory allocator claims they are fast, scalable and memory efficient!! But not all allocators can be suited well for our application. Memory hungry application’s performance largely depends on memory allocator performance. In this post, I will only talk about ‘glibc malloc’ memory allocator. In future, I am hoping to cover up other memory allocators. Throughout this post, for better understanding of ‘glibc malloc’, I will link its [recent](https://sourceware.org/ml/libc-alpha/2014-09/msg00088.html) source code. So buckle up, lets get started with glibc malloc!!

*Example*:

```
/* Per thread arena example. */
#include <stdio.h>
#include <stdlib.h>
#include <pthread.h>
#include <unistd.h>
#include <sys/types.h>

void* threadFunc(void* arg) {
        printf("Before malloc in thread 1\n");
        getchar();
        char* addr = (char*) malloc(1000);
        printf("After malloc and before free in thread 1\n");
        getchar();
        free(addr);
        printf("After free in thread 1\n");
        getchar();
}

int main() {
        pthread_t t1;
        void* s;
        int ret;
        char* addr;

        printf("Welcome to per thread arena example::%d\n",getpid());
        printf("Before malloc in main thread\n");
        getchar();
        addr = (char*) malloc(1000);
        printf("After malloc and before free in main thread\n");
        getchar();
        free(addr);
        printf("After free in main thread\n");
        getchar();
        ret = pthread_create(&t1, NULL, threadFunc, NULL);
        if(ret)
        {
                printf("Thread creation error\n");
                return -1;
        }
        ret = pthread_join(t1, &s);
        if(ret)
        {
                printf("Thread join error\n");
                return -1;
        }
        return 0;
}
```

*Output Analysis*:

*Before malloc in main thread:* In the below output we can see that there is NO heap segment yet and no per thread stack too since thread1 is not yet created.

```
sploitfun@sploitfun-VirtualBox:~/ptmalloc.ppt/mthread$ ./mthread 
Welcome to per thread arena example::6501
Before malloc in main thread
...
sploitfun@sploitfun-VirtualBox:~/ptmalloc.ppt/mthread$ cat /proc/6501/maps
08048000-08049000 r-xp 00000000 08:01 539625     /home/sploitfun/ptmalloc.ppt/mthread/mthread
08049000-0804a000 r--p 00000000 08:01 539625     /home/sploitfun/ptmalloc.ppt/mthread/mthread
0804a000-0804b000 rw-p 00001000 08:01 539625     /home/sploitfun/ptmalloc.ppt/mthread/mthread
b7e05000-b7e07000 rw-p 00000000 00:00 0 
...
sploitfun@sploitfun-VirtualBox:~/ptmalloc.ppt/mthread$
```

*NOTE*: When user request size is more than 128 KB ( lets say malloc(132*1024)) and when there is not enough space in an arena to satisfy user request, memory is allocated using mmap syscall (and NOT using sbrk) irrespective of whether a request is made from main arena or thread arena.

```
sploitfun@sploitfun-VirtualBox:~/ptmalloc.ppt/mthread$ ./mthread 
Welcome to per thread arena example::6501
Before malloc in main thread
After malloc and before free in main thread
After free in main thread
Before malloc in thread 1
After malloc and before free in thread 1
...
sploitfun@sploitfun-VirtualBox:~/ptmalloc.ppt/mthread$ cat /proc/6501/maps
08048000-08049000 r-xp 00000000 08:01 539625     /home/sploitfun/ptmalloc.ppt/mthread/mthread
08049000-0804a000 r--p 00000000 08:01 539625     /home/sploitfun/ptmalloc.ppt/mthread/mthread
0804a000-0804b000 rw-p 00001000 08:01 539625     /home/sploitfun/ptmalloc.ppt/mthread/mthread
0804b000-0806c000 rw-p 00000000 00:00 0          [heap]
b7500000-b7521000 rw-p 00000000 00:00 0 
b7521000-b7600000 ---p 00000000 00:00 0 
b7604000-b7605000 ---p 00000000 00:00 0 
b7605000-b7e07000 rw-p 00000000 00:00 0          [stack:6594]
...
sploitfun@sploitfun-VirtualBox:~/ptmalloc.ppt/mthread$
```

**Arena:**

*Number of arena’s*: In above example, we saw main thread contains main arena and thread 1 contains its own thread arena. So can there be a one to one mapping between threads and arena, irrespective of number of threads? Certainly not. An insane application can contain more number of threads (than number of cores), in such a case, having one arena per thread becomes bit expensive and useless. Hence for this reason, application’s [arena limit is based on number of cores](https://github.com/sploitfun/lsploits/blob/master/glibc/malloc/arena.c#L847) present in the system.

```
For 32 bit systems:
     Number of arena = 2 * number of cores.
For 64 bit systems:
     Number of arena = 8 * number of cores.
```

*Multiple Arena*:

Example: Lets say a multithreaded application (4 threads – Main thread + 3 user threads) runs on a 32 bit system which contains 1 core. Here no of threads (4) > 2*no of cores (2). Hence in such a case, ‘glibc malloc’ makes sure that multiple arenas are shared among all available threads. But how its shared?

- When main thread, calls malloc for the first time [already created main arena](https://github.com/sploitfun/lsploits/blob/master/glibc/malloc/malloc.c#L1740) is used without any contention.
- When thread 1 and thread 2 calls malloc for the first time, [a new arena is created](https://github.com/sploitfun/lsploits/blob/master/glibc/malloc/arena.c#L870) for them and its used without any contention. Until this point threads and arena have one-to-one mapping.
- When thread 3 calls malloc for the first time, number of arena limit is [calculated](https://github.com/sploitfun/lsploits/blob/master/glibc/malloc/arena.c#L847). Here arena limit is crossed, hence try [reusing](https://github.com/sploitfun/lsploits/blob/master/glibc/malloc/arena.c#L875) existing arena’s (Main arena or Arena 1 or Arena 2)
- Reuse:
  - [Once loop over](https://github.com/sploitfun/lsploits/blob/master/glibc/malloc/arena.c#L810) the available arenas, while looping [try](https://github.com/sploitfun/lsploits/blob/master/glibc/malloc/arena.c#L805) to lock that arena.
  - If locked successfully (lets say main arena is locked successfully), [return](https://github.com/sploitfun/lsploits/blob/master/glibc/malloc/arena.c#L826) that arena to the user.
  - If no arena is found free, [block](https://github.com/sploitfun/lsploits/blob/master/glibc/malloc/arena.c#L819) for the arena next in line.
- Now when thread 3 calls malloc (second time), malloc will [try to use last accessed arena](https://github.com/sploitfun/lsploits/blob/master/glibc/malloc/malloc.c#L2884) (main arena). If main arena is free its used else thread3 is blocked until main arena gets freed. Thus now main arena is shared among main thread and thread 3.

Pictorial view of main arena and thread arena (single heap segment):

![](https://docs.google.com/drawings/d/1367fdYcRTvkyfZ_s27yg6oJp5KYsVAuYqPf8szbRNc0/pub?w=960&h=720)

*Fast Bin*: Chunks of size [16](https://github.com/sploitfun/lsploits/blob/master/glibc/malloc/malloc.c#L1249) to [80](https://github.com/sploitfun/lsploits/blob/master/glibc/malloc/malloc.c#L1600) bytes is called a fast chunk. Bins holding fast chunks are called fast bins. Among all the bins, fast bins are faster in memory allocation and deallocation.

- Number of bins – [10](https://github.com/sploitfun/lsploits/blob/master/glibc/malloc/malloc.c#L1680)
  - Each fast bin contains a single linked list (a.k.a binlist) of free chunks. Single linked list is used since in fast bins chunks are not removed from the middle of the list. Both addition and deletion happens at the front end of the list – LIFO.
- Chunk size – [8 bytes apart](https://github.com/sploitfun/lsploits/blob/master/glibc/malloc/malloc.c#L1595)
  - Fast bins contain a binlist of chunks whose sizes are 8 bytes apart. ie) First fast bin (index 0) contains binlist of chunks of size 16 bytes, second fast bin (index 1) contains binlist of chunks of size  24 bytes and so on…
  - Chunks inside a particular fast bin are of same sizes.
- During [malloc initialization](https://github.com/sploitfun/lsploits/blob/master/glibc/malloc/malloc.c#L1778), maximum fast bin size is [set](https://github.com/sploitfun/lsploits/blob/master/glibc/malloc/malloc.c#L1795) to [64](https://github.com/sploitfun/lsploits/blob/master/glibc/malloc/malloc.c#L794) (!80) bytes. Hence by default chunks of size 16 to 64 is categorized as fast chunks.
- No Coalescing – Two chunks which are free can be adjacent to each other, it doesnt get combined into single free chunk. No coalescing could result in external fragmentation but it speeds up free!!
- malloc(fast chunk) –
  - Initially [fast bin max size](https://github.com/sploitfun/lsploits/blob/master/glibc/malloc/malloc.c#L1765) and [fast bin indices](https://github.com/sploitfun/lsploits/blob/master/glibc/malloc/malloc.c#L1680) would be empty and hence eventhough user requested a fast chunk, instead of [fast bin code](https://github.com/sploitfun/lsploits/blob/master/glibc/malloc/malloc.c#L3330), [small bin code](https://github.com/sploitfun/lsploits/blob/master/glibc/malloc/malloc.c#L3367) tries to service it.
  - Later when its not empty, fast bin index is [calculated](https://github.com/sploitfun/lsploits/blob/master/glibc/malloc/malloc.c#L3332) to retrieve its corresponding binlist.
  - First chunk from the above retrieved binlist is [removed](https://github.com/sploitfun/lsploits/blob/master/glibc/malloc/malloc.c#L3341) and [returned](https://github.com/sploitfun/lsploits/blob/master/glibc/malloc/malloc.c#L3355) to the user.
- free(fast chunk) –
  - Fast bin index is [calculated](https://github.com/sploitfun/lsploits/blob/master/glibc/malloc/malloc.c#L3887) to retrieve its corresponding binlist.
  - This free chunk gets [added at the front position](https://github.com/sploitfun/lsploits/blob/master/glibc/malloc/malloc.c#L3908) of the above retrieved binlist.

![](https://docs.google.com/drawings/d/144diIfbLqUmOPlAWbtP45mGsZlIl3PZWJvvH-cvQziU/pub?w=960&h=720)

How locality of reference is achieved?

Now when [user subsequently request’s a small chunk and if the last remainder chunk is the only chunk in unsorted bin](https://github.com/sploitfun/lsploits/blob/master/glibc/malloc/malloc.c#L3449), last remainder chunk is [split](https://github.com/sploitfun/lsploits/blob/master/glibc/malloc/malloc.c#L3455) into two, user chunk gets returned to the user and remainder chunk gets added to the unsorted bin. In addition to it, [it becomes the new last remainder chunk](https://github.com/sploitfun/lsploits/blob/master/glibc/malloc/malloc.c#L3458). Thus subsequent memory allocations end up being next to each other.
