In [earlier blog entries](https://securitylab.github.com/research/fuzzing-sockets-FTP/) about fuzzing sockets, I explained how to fuzz FTP servers and detailed [how I fuzzed FreeRDP](https://securitylab.github.com/research/fuzzing-sockets-FreeRDP/). In this third and last part of our Fuzzing Sockets series, I will focus on the HTTP protocol and, more specifically, I will target the [**Apache HTTP Server**](https://httpd.apache.org/).

As one of the most popular web servers out there, the Apache HTTP server doesn’t need any introduction. Apache HTTP was one of the first HTTP servers, with development dating back to 1995. With a market share of 26% as of Jan. 2021, it is the second most used web server on the internet —currently running on more than [300.000.000 servers](https://news.netcraft.com/archives/category/web-server-survey/)—only slightly trailing behind Nginx (31%).

I’m going to detail my Apache fuzzing research in three parts. In this first episode, I’ll do a brief introduction on how Apache HTTP works, and I’ll give you some insights into custom mutators and how they can be applied to the HTTP protocol effectively.

Let’s get going!

## Custom mutators

In contrast with pure random input generation, mutational fuzzing introduces small changes to existing inputs that may still keep the input valid, yet exercise new behavior. That is what we call **“mutators”**.

By default, AFL fuzzer implements basic mutators like bit flipping, byte increments/decrements, simple arithmetics, or block splicing. These mutators provide overall good results, especially in binary formats, but they have limited success when applied to text-based formats such as HTTP. That is why I decided to create some additional mutators specifically for the task of fuzzing the HTTP protocol. You can find the code on the [following link](https://github.com/antonio-morales/Apache-HTTP-Fuzzing/tree/main/Custom%20mutators)

Some of the mutation strategies I’ve focused on for this exercise include:

- Piece swapping: swap parts of two different requests
  - Line swapping: Swap lines of two different HTTP requests
  - Word swapping: Swap words of two different HTTP requests
- Charsets bruteforce: bruteforce on certain character sets
  - 1-byte bruteforce: `0x00 – 0xFF`
  - 2 bytes bruteforce: `0x0000 – 0xFFFF`
  - 3 letters bruteforce: `[a-z]{3}`
  - 4 digits bruteforce: `[0-9]{4}`
  - 3 letters & numbers bruteforce: `([a-z][0-9){3}`
  - 3bytes / 4 bytes strings bruteforce: it does bruteforce using all 3/4 bytes strings in the input file.

![Example of Line swapping custom mutator](https://github.blog/wp-content/uploads/2024/11/image1.png?w=1024&resize=1024%2C384)

![Example of word swapping custom mutator](https://github.blog/wp-content/uploads/2024/11/image2.png?w=1024&resize=1024%2C290)

You can find the additional functions that you will need to include to be able to use these custom mutators [here](https://github.com/antonio-morales/Apache-HTTP-Fuzzing/blob/main/Custom%20mutators/Mutators_aux.c).

### Custom grammar

Another approach is to use a grammar-based mutator. In addition to using custom mutators I used a custom grammar for fuzzing HTTP using a tool that was recently added to AFL++: [Grammar-Mutator](https://github.com/AFLplusplus/Grammar-Mutator).

Using Grammar-Mutator is as easy as:

```
make GRAMMAR_FILE=grammars/http.json
./grammar_generator-http 100 100 ./seeds ./trees
```

And then

```
export AFL_CUSTOM_MUTATOR_LIBRARY=./libgrammarmutator-http.so
export AFL_CUSTOM_MUTATOR_ONLY=1
afl-fuzz …
```

## Apache Fuzzing TL;DR

For those who prefer to get straight to the point (not that I recommend it! ), here is what you need to know to start fuzzing Apache HTTP yourself:

- Apply the patches to the source code:

```
patch -p2 < /Patches/Patch1.patch
patch -p2 < /Patches/Patch2.patch
```

- Configuring and building Apache HTTP:

```
CC=afl-clang-fast CXX=afl-clang-fast++ CFLAGS="-g -fsanitize=address,undefined -fno-sanitize-recover=all" CXXFLAGS="-g -fsanitize=address,undefined -fno-sanitize-recover=all" LDFLAGS="-fsanitize=address,undefined -fno-sanitize-recover=all -lm" ./configure --prefix='/home/user/httpd-trunk/install' --with-included-apr --enable-static-support --enable-mods-static=few --disable-pie --enable-debugger-mode --with-mpm=prefork --enable-negotiation=static --enable-auth-form=static --enable-session=static --enable-request=static --enable-rewrite=static --enable-auth_digest=static --enable-deflate=static --enable-brotli=static --enable-crypto=static --with-crypto --with-openssl --enable-proxy_html=static --enable-xml2enc=static --enable-cache=static --enable-cache-disk=static --enable-data=static --enable-substitute=static --enable-ratelimit=static --enable-dav=static
make -j8
make install
```

- Running the fuzzer:

```
AFL_MAP_SIZE=256000 SHOW_HOOKS=1 ASAN_OPTIONS=detect_leaks=0,abort_on_error=1,symbolize=0,debug=true,check_initialization_order=true,detect_stack_use_after_return=true,strict_string_checks=true,detect_invalid_pointer_pairs=2 AFL_DISABLE_TRIM=1 ./afl-fuzz -t 2000 -m none -i '/home/antonio/Downloads/httpd-trunk/AFL/afl_in/' -o '/home/antonio/Downloads/httpd-trunk/AFL/afl_out_40' -- '/home/antonio/Downloads/httpd-trunk/install/bin/httpd' -X @@
```

- [Patch1](https://github.com/antonio-morales/Apache-HTTP-Fuzzing/blob/main/Patches/Patch1.patch)
- [Patch2](https://github.com/antonio-morales/Apache-HTTP-Fuzzing/blob/main/Patches/Patch2.patch)
- [Apache example conf](https://github.com/antonio-morales/Apache-HTTP-Fuzzing/tree/main/Conf%20Example)
- [Some input case examples](https://github.com/antonio-morales/Apache-HTTP-Fuzzing/tree/main/Input%20Case)
- [Dictionary example](https://github.com/antonio-morales/Apache-HTTP-Fuzzing/blob/main/Dictionaries/http_request_fuzzer.dict.txt)
- [Custom mutator examples](https://github.com/antonio-morales/Apache-HTTP-Fuzzing/tree/main/Custom%20mutators)
- [Custom grammar example](https://github.com/antonio-morales/Apache-HTTP-Fuzzing/blob/main/Custom%20Grammars/http.json)

## References

- <https://httpd.apache.org/docs/current/>
- <https://animal0day.blogspot.com/2017/07/from-fuzzing-apache-httpd-server-to-cve.html>
- <https://www.fuzzingbook.org/html/MutationFuzzer.htm>
- <https://github.com/AFLplusplus/AFLplusplus>
