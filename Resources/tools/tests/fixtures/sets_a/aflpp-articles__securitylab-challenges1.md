In this two-part blog series, we’ll review some of the challenges we commonly face in our fuzzing workflows and provide ways to address these challenges. We’ll also discuss a variety of fuzzing methodologies and strategies that can improve our results.

The [second part](https://securitylab.github.com/resources/fuzzing-software-2) of this series will go deeper and cover some additional advanced fuzzing concepts.

As a practical example we’ll use vulnerabilities we found in VLC Media Player through our fuzzing efforts with the AFL and AFL++ toolchains.

[Learn more about the VLC vulnerabilities](https://securitylab.github.com/research/vlc-vulnerability-heap-overflow/)

## Fuzzing command-line arguments

Often, the project that we’re analyzing supports a variety of configuration options that can be set by command line parameters. While these arguments can be set as just another static parameter in our fuzzer configuration, we’re generally interested in testing all possible inputs and configurations to broaden our attack surface.

Including dynamic command-line arguments in our fuzzing allows us to find bugs that only arise under certain configurations. For example, in the case of VLC, the [CVE-2019-14535](https://cve.mitre.org/cgi-bin/cvename.cgi?name=CVE-2019-14535) vulnerability can only be triggered if the video is forwarded. One way to accomplish this is to set the command-line option “–start-time” with a value of type float (https://wiki.videolan.org/VLC_command-line_help).

This can be implemented into our fuzzing workflow by representing command-line arguments with the type of data they contain (bool, float, string, etc). The following examples illustrate this idea:

- Boolean arguments can be represented using 1 bit:

``` plaintext
Playlist
 These options define the behavior of the playlist. Some of them can be overridden in the playlist dialog box.

  -Z, --random, --no-random      Play files randomly forever
                                 (default disabled)
          VLC will randomly play files in the playlist until interrupted.

  -L, --loop, --no-loop          Repeat all
                                 (default disabled)
          VLC will keep playing the playlist indefinitely.

  -R, --repeat, --no-repeat      Repeat current item
                                 (default disabled)
          VLC will keep playing the current playlist item.

      --play-and-exit, --no-play-and-exit 
                                 Play and exit
                                 (default disabled)
          Exit if there are no more items in the playlist.

      --play-and-stop, --no-play-and-stop 
                                 Play and stop
                                 (default disabled)
          Stop the playlist after each played playlist item.

      --play-and-pause, --no-play-and-pause 
                                 Play and pause
                                 (default disabled)
          Pause each item in the playlist on the last frame.

      --start-paused, --no-start-paused 
                                 Start paused
                                 (default disabled)
          Pause each item in the playlist on the first frame.

      --playlist-autostart, --no-playlist-autostart 
                                 Auto start
                                 (default enabled)
```

- Float and integer arguments can be represented using 4/8 bytes:

``` plaintext
Grain video filter (grain)
 Adds filtered gaussian noise

      --grain-variance=<float [0.000000 .. 10.000000]> 
                                 Variance
          Variance of the gaussian noise

      --grain-period-min=<integer [1 .. 64]> 
                                 Minimal period
          Minimal period of the noise grain in pixel

      --grain-period-max=<integer [1 .. 64]> 
                                 Maximal period
          Maximal period of the noise grain in pixel
```

- Variable-length strings can be represented using a fixed-size array:

  ``` plaintext
  Scene video filter (scene)
   Send your video to picture files

      --scene-format=<string>    Image format
          Format of the output images (png, jpeg, ...).
  ```

A straightforward way to configure fuzzing input for the command-line arguments is as follows:

1.  First, calculate the total number of bytes required for the new block. For this, take the sum of the length in bytes of each argument data type. In our example, the total is 50 bytes (8x1 bit + 3x4 bytes + 37 bytes).

2.  Prepend a zeroed block of 50 bytes to the input file.  
    The content of this block will be progressively mutated by the fuzzer.

3.  Finally, add a code snippet to the code in order to assign each block position an input variable.

![](https://securitylab.github.com/assets/img/post-images/FuzzingSoftware1/1.png)`</img>`

Figure 1 - Prepending a zeroed block to the beginning of the input file

``` c
    unsigned char arguments[50] = {0};
    fread(arguments, 1, 50, inputFile);
    
    randomArg = (arguments[0] >> 7) & 1;
    loopArg = (arguments[0] >> 6) & 1;
    repeatArg = (arguments[0] >> 5) & 1;
    playAndExit = (arguments[0] >> 4) & 1;
    playAndStop = (arguments[0] >> 3) & 1;
	playAndPause = (arguments[0] >> 2) & 1;
	startPaused = (arguments[0] >> 1) & 1;
	playlistAutostart = (arguments[0] >> 0) & 1;
    
    memcpy(&grain-variance, arguments[1], 4);
    memcpy(&grain-period-min, arguments[5], 4);
    memcpy(&grain-period-max, arguments[9], 4);
    
    memcpy(scene-format, arguments[13], 50-13);
    
    //File content starts at inputFile[50]
```

Example of code snippet for command-line arguments assignment

This process allows us to test input file data and command-line arguments at the same time. In other words, we can now dynamically fuzz the various configurations of the target program.

For an input corpus containing several files, we can automate this process by creating a script that prepends the required length to the original input files. And you can speed up the fuzzing process considerably by using multiple valid configuration combinations as your seed data instead of filling the files with zeroes.

Specific dictionary entries can also be added to the current fuzzing session, which we’ll cover in the section about providing a custom dictionary. Note that this approach is equally valid for cases where settings are read from configuration files.

![](https://securitylab.github.com/assets/img/post-images/FuzzingSoftware1/17.png)`</img>`

Figure 14 - Dictionary listing example for each module

# To be continued…

The [second part](https://securitylab.github.com/resources/fuzzing-software-2) of this series will go deeper and cover some additional advanced fuzzing concepts.

### Need more information?

I’ve used the following resources in this blog post:

- [AFL repository](https://github.com/google/AFL)
- [AFL++ repository](https://github.com/vanhauser-thc/AFLplusplus)
- [CodeQL](https://codeql.com)
- [Lafintel blog](http://lafintel.wordpress.com)
- [VideoLAN wiki](https://wiki.videolan.org/)
