![People on roller coaster](https://media.graphcms.com/resize=width:728,height:486,fit:clip/output=quality:70/auto_image/compress/oVselvNQQm6MenLQ06Fm)

Photo by [2Photo Pots](https://unsplash.com/@2photopots?utm_content=creditCopyText&utm_medium=referral&utm_source=unsplash) on [Unsplash](https://unsplash.com/photos/six-person-riding-on-roller-coaster-at-daytime-W8DhWtAed5U?utm_content=creditCopyText&utm_medium=referral&utm_source=unsplash)

### Introduction

If you're writing an emulator, I'm going to take a wild guess that you've tried to make your own game or game engine at one point, haven't you? At some point, you've most likely written a game loop, the heartbeat that drives the game forward. Writing an emulator is no different since it requires a game loop. I will discuss two game loop paradigms, polling, and scheduler-based game loops, and when to apply each.

### Prerequisite

- Some emulator experience
- Same game dev experience

### Polling-Based Game Loop

Most of us should be familiar with the traditional polling game loop:

``` java
public void pollingGameLoop() {
  while (true) {
    processInput();
    update();
    renderFrame();
  }
}
```

A polling game loop is simple and effective! In an emulator, it's a little different. The update function for an emulator contains complex looping logic like stepping the CPU and updated system components. For us, this is what the focus is. Here's what a polling game loop would look like in an emulator update function:

``` java
public void pollingEmulatorRunFrame() {
  int totalCycles = 0;

  while (totalCycles < CYCLES_PER_FRAME) {
    // Progress the CPU by one instruction, each instruction 
    // averages between 2-4 cycles.
    int executedCycles = cpu.executeInstruction();

    // Update subsystems.
    gpu.update(executedCycles, interrupt, dma);
    apu.update(executedCycles);
    timers.update(executedCycles, interrupt);
    dma.update(executedCycles);
    interrupts.update(executedCycles);

    totalCycles += executedCycles;
  }
}
```

Another improvement is the CPU can run freely! Instead of stepping the CPU one instruction at a time, we tell the CPU how many cycles to run, handle the proper event, and queue new ones. We no longer waste CPU resources by needlessly polling components.

I wonder if instructing the CPU to run a certain amount of instructions generates better assembly than stepping the CPU one instruction at a time. 🤔

Take my racing analogy from before, instead of taking a step and then stopping to look and tie your shoes. Instead, you are told to run some meters, then you are free to stop and tie your shoes. Another benefit is further decoupling by components not knowing each other. Component events that depend on each other are scheduled and handled independently. Overall, we now have efficient CPU utilization, decoupled components, and scalable code.

### FPS Comparison

Don't just take my word for it, here are both loop implementations running on my GBA emulator (written in Golang btw):

#### Polling-Based Gameplay

*Video:* [RJVdPJpsQ7arL2GePWhX](https://us-east-1.graphassets.com/AQCULhpXqR4ORhEGqTS46z/RJVdPJpsQ7arL2GePWhX)

#### Scheduler-Based Gameplay

*Video:* [fftNKyNER2GNd1yTobjG](https://us-east-1.graphassets.com/AQCULhpXqR4ORhEGqTS46z/fftNKyNER2GNd1yTobjG)

Consider signing up for my [newsletter](https://gregorygaines.substack.com/subscribe) or [supporting me](https://www.gregorygaines.com/support/) if you enjoyed the article.

Thanks, and take care!
