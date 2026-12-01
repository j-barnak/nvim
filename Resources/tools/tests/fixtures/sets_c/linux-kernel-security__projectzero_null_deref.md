# Exploiting null-dereferences in the Linux kernel

[2023-Jan-19](https://googleprojectzero.blogspot.com/2023/01/exploiting-null-dereferences-in-linux.html) Seth Jenkins

Posted by Seth Jenkins, Project Zero

For a fair amount of time, null-deref bugs were a highly exploitable kernel bug class. Back when the kernel was able to access userland memory without restriction, and userland programs were still able to map the zero page, there were many easy techniques for exploiting null-deref bugs. However with the introduction of modern exploit mitigations such as SMEP and SMAP, as well as `mmap_min_addr` preventing unprivileged programs from mmap’ing low addresses, null-deref bugs are generally not considered a security issue in modern kernel versions. This blog post provides an exploit technique demonstrating that treating these bugs as universally innocuous often leads to faulty evaluations of their relevance to security.

## Example null-deref bug

When a kernel oops unceremoniously ends a task, any refcounts that the task was holding remain held, even though all memory associated with the task may be freed when the task exits. Let’s look at an example - an otherwise unrelated bug I coincidentally discovered in the very recent past:

```
static int show_smaps_rollup(struct seq_file *m, void *v)
{
        struct proc_maps_private *priv = m->private;
        struct mem_size_stats mss;
        struct mm_struct *mm;
        struct vm_area_struct *vma;
        unsigned long last_vma_end = 0;
        int ret = 0;

        priv->task = get_proc_task(priv->inode); //task reference taken
        if (!priv->task)
                return -ESRCH;

        mm = priv->mm; //With no vma's, mm->mmap is NULL
        if (!mm || !mmget_not_zero(mm)) { //mm reference taken
                ret = -ESRCH;
                goto out_put_task;
        }

        memset(&mss, 0, sizeof(mss));

        ret = mmap_read_lock_killable(mm); //mmap read lock taken
        if (ret)
                goto out_put_mm;

        hold_task_mempolicy(priv);

        for (vma = priv->mm->mmap; vma; vma = vma->vm_next) {
                smap_gather_stats(vma, &mss);
                last_vma_end = vma->vm_end;
        }

        show_vma_header_prefix(m, priv->mm->mmap->vm_start,last_vma_end, 0, 0, 0, 0); //the deref of mmap causes a kernel oops here
        seq_pad(m, ' ');
        seq_puts(m, "[rollup]\n");

        __show_smap(m, &mss, true);

        release_task_mempolicy(priv);
        mmap_read_unlock(mm);

out_put_mm:
        mmput(mm);
out_put_task:
        put_task_struct(priv->task);
        priv->task = NULL;

        return ret;
}
```

This file is intended simply to print a set of memory usage statistics for the respective process. Regardless, [this bug report](https://lore.kernel.org/lkml/20221003224531.1930646-1-sethjenkins@google.com/T/) reveals a classic and otherwise innocuous null-deref bug within this function. In the case of a task that has no VMA’s mapped at all, the task’s `mm_struct mmap` member will be equal to NULL. Thus the `priv->mm->mmap->vm_start` access causes a null dereference and consequently a kernel oops. This bug can be triggered by simply `read`’ing `/proc/[pid]/smaps_rollup` on a task with no VMA’s (which itself can be stably created via `ptrace`):

![Kernel log showing the oops condition backtrace](https://googleprojectzero.blogspot.com/images/oldblog/blogger.googleusercontent.com/img/b/R29vZ2xl/AVvXsEjW-7G_s1138_image1.png)

This kernel oops will mean that the following events occur:

1.  The associated `struct file` will have a refcount leaked if `fdget` took a refcount (we’ll try and make sure this doesn’t happen later)
2.  The associated `seq_file` within the `struct file` has a mutex that will forever be locked (any future reads/writes/lseeks etc. will hang forever).
3.  The `task struct` associated with the `smaps_rollup` file will have a refcount leaked
4.  The `mm_struct’s mm_users` refcount associated with the task will be leaked
5.  The `mm_struct’s` mmap lock will be permanently readlocked (any future write-lock attempts will hang forever)

Our final refcount leaking overflow strategy is as follows:

1.  Process A forks a process B
2.  Process B issues `PTRACE_TRACEME` so that when it segfaults upon return from `munmap` it won’t go away (but rather will enter tracing stop)
3.  Proces B clones with `CLONE_VM | CLONE_PTRACE` another process C
4.  Process B `munmap`’s its entire virtual memory address space - this also unmaps process C’s virtual memory address space.
5.  Process A forks new children D and E which will access (B|C)’s `smaps_rollup` file respectively
6.  (D|E) opens (B|C)’s `smaps_rollup` file and performs a read which will oops, causing (D|E) to die. `mm_users` will be refcount leaked/incremented once per oops
7.  Process A goes back to step 5 ~2³² times

The above strategy can be rearchitected to run in parallel (across **processes** not threads, because of roadblock 4) and improve performance. On server setups that print kernel logging to a serial console, generating 2³² kernel oopses takes over 2 years. However on a vanilla Kali Linux box using a graphical interface, a demonstrative proof-of-concept takes only about 8 days to complete! At the completion of execution, the `mm_users` refcount will have overflowed and be set to zero, even though this `mm` is currently in use by multiple processes and can still be referenced via the `proc` filesystem.
