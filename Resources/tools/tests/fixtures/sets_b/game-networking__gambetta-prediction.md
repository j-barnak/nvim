# Fast-Paced Multiplayer (Part II): Client-Side Prediction and Server Reconciliation

## Introduction

In the [first article](https://www.gabrielgambetta.com/client-server-game-architecture.html) of this series, we explored a client-server model with an authoritative server and dumb clients that just send inputs to the server, and then render the updated game state when the server sends it.

A naive implementation of this scheme leads to a delay between user commands and changes on the screen; for example, the player presses the right arrow key, and the character takes half a second before it starts moving. This is because the client input must first travel to the server, the server must process the input and calculate a new game state, and the updated game state must reach the client again.

![Effect of network delays.](https://www.gabrielgambetta.com/img/fpm2-01.png)

In a networked environment such as the internet, where delays can be ten or hundreds of milliseconds, a game may feel unresponsive at best, or in the worst case, be completely unplayable. In this article, we’ll find ways to minimize or even eliminate that problem.

## Server reconciliation

The key to fix this problem is to realize that the client sees the game world *in present time*, but because of lag, the updates it gets from the server are actually the state of the game *in the past*. By the time the server sent the updated game state, it hadn’t processed all the commands sent by the client.

This isn’t terribly difficult to work around, though. First, the client adds a sequence number to each request; in our example, the first key press is request #1, and the second key press is request #2. Then, when the server replies, it includes the sequence number of the last input it processed:

![Client-side prediction + server reconciliation.](https://www.gabrielgambetta.com/img/fpm2-05.png)

Now, at **t = 250**, the server says “**based on what I’ve seen up to your request #1, your position is x = 11**”. Because the server is authoritative, it sets the character position at **x = 11**. Now let’s assume the client keeps a copy of the requests it sends to the server. Based on the new game state, it knows the server has already processed request #1, so it can discard that copy. But it also knows the server still has to send back the result of processing request #2. So applying client-side prediction again, the client can calculate the “present” state of the game based on the last authoritative state sent by the server, plus the inputs the server hasn’t processed yet.

So, at **t = 250**, the client gets “**x = 11, last processed request = #1**”. It discards its copies of sent input up to #1 – but it retains a copy of #2, which hasn’t been acknowledged by the server. It updates its internal game state with what the server sent, **x = 11**, and then applies all the input still not seen by the server – in this case, input #2, “move to the right”. The end result is **x = 12**, which is correct.

Continuing with our example, at **t = 350** a new game state arrives from the server; this time it says “**x = 12, last processed request = #2**”. At this point, the client discards all input up to #2, and updates the state with **x = 12**. There’s no unprocessed input to replay, so processing ends there, with the correct result.

### Summary

When using an authoritative server, you need to give the player the illusion of responsiveness, while you wait for the server to actually process your inputs. To do this, the client simulates the results of the inputs. When the updated server state arrives, the predicted client state is recomputed from the updated state and the inputs the client sent but the server hasn’t acknowledged yet.
