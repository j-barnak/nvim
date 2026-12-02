```c
 1   ssize_t __do_sys_add_key(const char __user *_desc) {
 2     ssize_t ret;
 3     size_t len = strnlen_user(_desc) + 1;
 4     char *desc = kmalloc(len, GFP_KERNEL);
 5     size_t n = copy_from_user(desc, _desc, len);
 6     if (n) goto ERR;
 7     desc[len - 1] = 0;
 8     if (IS_INVALID(desc)) goto ERR;
 9     ... /* add_key code execution */
10   ERR:
11     kfree(desc);
12     return ret;
13   }
```

*Listing 1:* The `add_key` syscall serves as a measurement primitive to determine whether Line 4 allocates a new chunk.

```c
 1   size_t timed_alloc(int *time) {
 2     /* allocate the 64 byte struct snd_ctl_file */
 3     int fd = open("/dev/snd/controlC0", O_RDONLY);
 4     /* timed allocation with invalid add_key */
 5     char _desc[64] = INVALID_DESC;
 6     size_t t0 = rdtsc_begin();
 7     add_key(_desc);
 8     size_t t1 = rdtsc_end();
 9     *time = t1 - t0;
10     /* return allocated object */
11     return fd;
12   }
```

*Listing 2:* An example of a 64 byte allocation from userspace, where Line 3 allocates a `snd_ctl_file` object. Between Lines 6 and 8, we use the `add_key` measurement primitive to determine whether a new chunk was allocated.
