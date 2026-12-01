# 10 Build Environment

Here are the steps you need to follow to get started on Project 4.

1. Create a copy of your entire Project 3 kernel directory in a directory called `p4`.
2. Into that directory, download the Project 4 tarball, proj4.tar.gz.
3. Extract the tarball via

```bash
tar xfz proj4.tar.gz
```

You should have a new directory called “boot” and an updated version of `update.sh`.

4. Verify that you are happy with the filenames contained in `boot/config.mk`.
5. You can delete the tarball now.
6. Run “make update”. You should now observe more files in the boot/ directory.
7. Run “make”. This will *fail*, see below.

Your boot0 and boot1 and your kernel are installed in the disk image by a program called `mkimage.sh`. It will demand that you provide it with a boot0 which is exactly 512 bytes long and with a boot1 which is no larger than 8.5 kB. Since the template boot0.S we provide you with doesn’t generate a valid boot sector, the build will fail.

You may find it useful to invoke `mkimage.sh` manually in order to mix and match various boot0, boot1, and kernel images. For example, you can try our special alternate kernel payload by running the command below.

```
gunzip payload.gz
boot/mkimage.sh bootfd.img temp/boot0 temp/boot1 payload
```
