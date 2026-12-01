# Control groups, part 7: To unity and beyond

August 13, 2014

This article was contributed by Neil Brown

------------------------------------------------------------------------

[Control groups](https://lwn.net/Articles/604609/)

The original justification for this series was so that we all could understand Linux control groups enough that we might be able to enjoy the occasional debates that crop up around them. It is now time to see how that worked — to see how well you, or I, can assess some proposal or challenge in the context of all the issues that appear to surround control groups. In this, the final installment of the series, we have two opportunities to test our new skills.

An obvious first target is the "unified hierarchy" that is available as a developer preview in Linux 3.16, which was [covered recently](https://lwn.net/Articles/601840/) on these pages. If you haven't done so already, now might be a good time to go back and re-read the article to see whether (and how) various issues we have found are being addressed. If you want to be thorough, read the [unified-hierarchy.txt](https://lwn.net/Articles/601923/) documentation too.

It might help to start by writing down a list of the issues that seemed important to you. It can also help to list some design patterns, or anti-patterns, to be on the lookout for. Four that I find helpful were identified in a previous series on the "Ghosts of Unix Past": [full exploitation](https://lwn.net/Articles/411845/), [conflated designs](https://lwn.net/Articles/412131/), [unfixable designs](https://lwn.net/Articles/414618/), and [high maintenance designs](https://lwn.net/Articles/416494/), all of which are summarized at the end of that last article.

#### The unified hierarchy: A score card

Having identified your key issues and arrived at your conclusions, you will no doubt want to either have them affirmed, or have an opportunity to defend them. To meet this need, I present some of my own conclusions.

*Taming the chaotic subsystems*

We have seen that the correlation between cgroup subsystems and elements of functionality is rather chaotic. This is not a new observation: at the [2011 Kernel Summit](https://lwn.net/Articles/464288/), Paul Turner was reported as saying that:

> Google would, based on its experience, rip apart a lot of the controllers and rework them in a better form.

While that sort of rewrite may be too much, it would be nice if we could de-emphasize the current division into subsystems in the hope that more meaningful groupings could emerge, possibly between the control of processes and the control of other resources. The unified hierarchy seems well-placed to advance this need, but unfortunately goes in the opposite direction. Lists of subsystems now appear throughout the cgroups filesystem in the `cgroup.controllers` and `cgroup.subtree_control` files. It is true that attribute files are already named after their subsystem, but having a `freezer.state` file makes sense whether "freezer" is a separate subsystem or just an element of functionality.

#### Auto-group Scheduling

As was [reported](https://lwn.net/Articles/418884/) in late 2010, there are ways other than cgroups to control groups of processes. Using the group scheduling support that was developed for cgroups, Mike Galbraith created a different, automatic mechanism to group processes together for scheduling.

This claim was never really challenged. The final implementation used "sessions" rather then "process groups", which certainly do get created less often. However, this doesn't really seem like the right grouping. If you run:

```
    make -j 40 >& log &
```

to compile your project, and then `frozen-bubble` to pass the time — both from the same terminal window — your game will compete with 40 processes instead of with one job.

It is fairly easy to test the overhead that a `fork()`+`exec()` suffers if a scheduler group is also created: `/bin/env /bin/echo hello` and `/bin/setsid /bin/echo hello` will do exactly the same things except the latter creates a new session and hence a new scheduler group (if both are run from a shell script, not from an interactive shell):

```
    time bash -c 'for i in {1..10000}; do /usr/bin/setsid /bin/echo hi ; done > /dev/null'
    time bash -c 'for i in {1..10000}; do /usr/bin/env /bin/echo hi ; done > /dev/null'
```

The difference between those two is certainly in the noise.

The second issue was [raised](http://thread.gmane.org/gmane.linux.kernel/1050575/focus=1063356) by Lennart Poettering: "On the desktop this is completely irrelevant." At the time this claim was made, it was true to a substantial extent, because auto-grouping was being done based on "controlling tty" and most desktop applications would equally have no controlling tty. A video editor and a browser would be in the same scheduling group, so the multiple rendering threads used by one could swamp the single thread used by the other. By the end of the discussion, it was again true to a different extent. Auto-grouping was now done based on "sessions", and most desktop session managers did not put each application into a different session. One session manager that was under development did: systemd already used `setsid()` as required.

#### Epilogue

I have certainly found this adventure to be very educational and I'm thankful that you could join me on it. It has achieved the goal of a deep understanding, but I cannot yet tell if it will achieve the goal of improving entertainment. When the next chapter in the cgroups story is revealed, I am prepare to be excited or dismayed; thrilled or disgusted; challenged or affirmed. But the one thing I don't expect to be is bored.
