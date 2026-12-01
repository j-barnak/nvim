### 5.4 Copying Strings and Arrays

You can use the functions described in this section to copy the contents of strings, wide strings, and arrays. The ‘`str`’ and ‘`mem`’ functions are declared in `string.h` while the ‘`w`’ functions are declared in `wchar.h`.

A helpful way to remember the ordering of the arguments to the functions in this section is that it corresponds to an assignment expression, with the destination array specified to the left of the source array. Most of these functions return the address of the destination array; a few return the address of the destination’s terminating null, or of just past the destination.

Most of these functions do not work properly if the source and destination arrays overlap. For example, if the beginning of the destination array overlaps the end of the source array, the original contents of that part of the source array may get overwritten before it is copied. Even worse, in the case of the string functions, the null byte marking the end of the string may be lost, and the copy function might get stuck in a loop trashing all the memory allocated to your program.

#### Function: `void * memcpy (void *restrict to, const void *restrict from, size_t size)`

Preliminary: | MT-Safe | AS-Safe | AC-Safe | See [POSIX Safety Concepts](https://sourceware.org/glibc/manual/latest/html_node/POSIX-Safety-Concepts.html).

The `memcpy` function copies `size` bytes from the object beginning at `from` into the object beginning at `to`. The behavior of this function is undefined if the two arrays `to` and `from` overlap; use `memmove` instead if overlapping is possible.

The value returned by `memcpy` is the value of `to`.

Here is an example of how you might use `memcpy` to copy the contents of an array:

```
struct foo *oldarray, *newarray;
int arraysize;
...
memcpy (new, old, arraysize * sizeof (struct foo));
```

#### Function: `void * mempcpy (void *restrict to, const void *restrict from, size_t size)`

Preliminary: | MT-Safe | AS-Safe | AC-Safe | See [POSIX Safety Concepts](https://sourceware.org/glibc/manual/latest/html_node/POSIX-Safety-Concepts.html).

The `mempcpy` function is nearly identical to the `memcpy` function. It copies `size` bytes from the object beginning at `from` into the object pointed to by `to`. But instead of returning the value of `to` it returns a pointer to the byte following the last written byte in the object beginning at `to`. I.e., the value is `((void *) ((char *) to + size))`.

This function is useful in situations where a number of objects shall be copied to consecutive memory positions.

```
void *
combine (void *o1, size_t s1, void *o2, size_t s2)
{
  void *result = malloc (s1 + s2);
  if (result != NULL)
    mempcpy (mempcpy (result, o1, s1), o2, s2);
  return result;
}
```

This function is a GNU extension.

#### Function: `char * strcpy (char *restrict to, const char *restrict from)`

Preliminary: | MT-Safe | AS-Safe | AC-Safe | See [POSIX Safety Concepts](https://sourceware.org/glibc/manual/latest/html_node/POSIX-Safety-Concepts.html).

This copies bytes from the string `from` (up to and including the terminating null byte) into the string `to`. Like `memcpy`, this function has undefined results if the strings overlap. The return value is the value of `to`.

#### Macro: `char * strdupa (const char *s)`

Preliminary: | MT-Safe | AS-Safe | AC-Safe | See [POSIX Safety Concepts](https://sourceware.org/glibc/manual/latest/html_node/POSIX-Safety-Concepts.html).

This macro is similar to `strdup` but allocates the new string using `alloca` instead of `malloc` (see [Automatic Storage with Variable Size](https://sourceware.org/glibc/manual/latest/html_node/Variable-Size-Automatic.html)). This means of course the returned string has the same limitations as any block of memory allocated using `alloca`.

For obvious reasons `strdupa` is implemented only as a macro; you cannot get the address of this function. Despite this limitation it is a useful function. The following code shows a situation where using `malloc` would be a lot more expensive.

```
#define _GNU_SOURCE 1
#include <paths.h>
#include <string.h>
#include <stdio.h>

const char path[] = _PATH_STDPATH;

int
main (void)
{
  char *wr_path = strdupa (path);
  char *cp = strtok (wr_path, ":");

  while (cp != NULL)
    {
      puts (cp);
      cp = strtok (NULL, ":");
    }
  return 0;
}
```

Please note that calling `strtok` using `path` directly is invalid. It is also not allowed to call `strdupa` in the argument list of `strtok` since `strdupa` uses `alloca` (see [Automatic Storage with Variable Size](https://sourceware.org/glibc/manual/latest/html_node/Variable-Size-Automatic.html)) can interfere with the parameter passing.

This function is only available if GNU CC is used.
