# Rooting with root cause: finding a variant of a Project Zero bug

In this blog, I’ll look at [CVE-2022-46395](https://developer.arm.com/Arm%20Security%20Center/Mali%20GPU%20Driver%20Vulnerabilities#Technical-Specifications), a variant of Project Zero issue [2327](https://bugs.chromium.org/p/project-zero/issues/detail?id=2327) (CVE-2022-36449) and show how it can be used to gain arbitrary kernel code execution and root privileges from the untrusted app domain on an Android phone that uses the Arm Mali GPU. I used a Pixel 6 device for testing and reported the vulnerability to Arm on November 17, 2022. It was fixed in the Arm Mali driver version [r42p0](https://developer.arm.com/downloads/-/mali-drivers/valhall-kernel), which was released publicly on January 27, 2023, and fixed in Android in the [May security update](https://source.android.com/docs/security/bulletin/2023-05-01#arm-components). I’ll go through imported memory in the Arm Mali driver, the root cause of Project Zero issue 2327, as well as exploiting a very tight race condition in CVE-2022-46395. A detailed timeline of this issue can be found [here](https://securitylab.github.com/advisories/GHSL-2022-127_Arm_Mali/).

## Imported memory in the Arm Mali driver

The Arm Mali GPU can be integrated in various devices (for example, see “Implementations” in [Mali (GPU) Wikipedia entry](https://en.wikipedia.org/wiki/Mali_(GPU))). It has been an attractive target on Android phones and has been targeted by in-the-wild exploits multiple times.

## Project zero issue 2327 (CVE-2022-36449)

When the `pages` of a `KBASE_MEM_TYPE_IMPORTED_USER_BUF` are not populated at import time, the memory can be used by submitting a GPU software job (“softjob”) that uses the imported memory as an external resource. I can submit a GPU job via the [`KBASE_IOCTL_JOB_SUBMIT`](https://android.googlesource.com/kernel/google-modules/gpu/+/refs/heads/android-gs-raviole-5.10-android13/mali_kbase/mali_kbase_core_linux.c#822) `ioctl` with the `BASE_JD_REQ_EXTERNAL_RESOURCES` requirement, and specify the GPU address of the shared user memory as its external resource:

``` cpp
struct base_external_resource extres = {
    .ext_resource = user_buf_addr;           //<------ GPU address of the imported user buffer
  };
  struct base_jd_atom atom1 = {
    .atom_number = 0,
    .core_req = BASE_JD_REQ_EXTERNAL_RESOURCES,
    .nr_extres = 1,
    .extres_list = (uint64_t)&extres,
    ...
  };
  struct kbase_ioctl_job_submit js1 = {
    .addr = (uint64_t)&atom1,
    .nr_atoms = 1,
    .stride = sizeof(atom1)
  };
  ioctl(mali_fd, KBASE_IOCTL_JOB_SUBMIT, &js1);
```

## CVE-2022-46395

The idea is to look for code that accesses the backing store of a memory region and see if it implicitly assumes that the backing store is only removed when either of the followings happens:

1.  When the memory region is freed, or
2.  When the backing store is shrunk by the `kbase_mem_shrink` call

It turns out that the [`kbase_vmap_prot`](https://android.googlesource.com/kernel/google-modules/gpu/+/refs/heads/android-gs-raviole-5.10-android13/mali_kbase/mali_kbase_mem_linux.c#3116) function had made these assumptions. The function `kbase_vmap_prot` is used by the driver to temporarily map the backing pages of a memory region to the kernel address space via [`vmap`](https://elixir.bootlin.com/linux/v5.10/source/mm/vmalloc.c#L2386) so that it can access them. It calls [`kbase_vmap_phy_pages`](https://android.googlesource.com/kernel/google-modules/gpu/+/refs/heads/android-gs-raviole-5.10-android13/mali_kbase/mali_kbase_mem_linux.c#3039) to perform the mapping. To prevent the region from being freed while the `vmap` is valid, a `kbase_vmap_struct` is created for the lifetime of the mapping, which also holds a reference to the `gpu_alloc` of the `kbase_va_region`:

``` cpp
static int kbase_vmap_phy_pages(struct kbase_context *kctx,
        struct kbase_va_region *reg, u64 offset_bytes, size_t size,
        struct kbase_vmap_struct *map)
{
    ...
    map->cpu_alloc = reg->cpu_alloc;
    ...
    map->gpu_alloc = reg->gpu_alloc;
    ...
    kbase_mem_phy_alloc_kernel_mapped(reg->cpu_alloc);
    return 0;
}
```

So, if both of the following are true, then I know the interrupt must have happened before the race window ended, but not inside the `kbase_vmap_prot` function:

1.  If an `KBASE_IOCTL_MEM_FREE` started during the interrupt in another thread returns before the `KBASE_IOCTL_SOFT_EVENT_UPDATE`
2.  The address `evt` has not been written to

## Conclusions

In this post I’ve shown how root cause analysis of CVE-2022-36449 revealed the unusual memory management in `KBASE_MEM_TYPE_IMPORTED_USER_BUF` memory region, which then led to the discovery of another vulnerability. This shows how important it is to carry out root cause analysis of existing vulnerabilities and to use the knowledge to identify new variants of an issue. While CVE-2022-46395 seems very difficult to exploit due to a very tight race window and the limited write primitive that can be achieved by the bug, I’ve demonstrated how techniques from [Racing against the clock—hitting a tiny kernel race window](https://googleprojectzero.blogspot.com/2022/03/racing-against-clock-hitting-tiny.html) can be used to exploit seemingly impossible race conditions, and how UAF in memory pages can be exploited reliably even with a very limited write primitive.
