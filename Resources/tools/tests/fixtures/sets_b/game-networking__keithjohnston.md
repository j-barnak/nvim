In Spotkin’s Game, [Contraption Maker](http://www.contraptionmaker.com), we wanted to add multiplayer support so that people could build cool contraptions together online. Some indie games that have multiplayer support simply ask you to enter the IP address of the server to connect to. This usually requires modifying your router configuration to allow port forwarding, or to set up a server on a public IP address. We wanted it to be a simpler experience, where one person just creates the server with a name like “Keith’s Server” and then another person can find that server in a list on their copy of the game and join. I found some great resources online that describe how to do this, which are listed at the end of the article.

Nothing in this post is groundbreaking, but the NAT punch-through trick is a bit, well, tricky – and I think another attempt to explain it might benefit someone out there trying to implement it for their game.

I should also point out that Contraption Maker is using UDP, and that although NAT punch-through can be done using TCP, I have no experience getting that to work. All of the advice in this post pertains to UDP only.

### How NAT Works

The port is used once again when the router decides which private IP address to put back into the packet before it sends it onto the private network, where your computer will be able to retrieve it. It remembers the port that your computer attached to the very first packet that came from your computer and arrived at the router and keeps a mapping table from that port to the port on the public side of the router that it chose to write into the packet it sent out the public side.

![NAT](https://keithjohnston.wordpress.com/wp-content/uploads/2014/02/nat.png?w=960&h=720)

### How NAT Punch-through Works

Confusing? It is. Here are some diagrams that illustrate the steps.

Step 1: Keith and Jon’s computers are behind their respective routers and start up Contraption Maker.

![Initial State](https://keithjohnston.wordpress.com/wp-content/uploads/2014/02/initial-state.png?w=960&h=720)

### Gotchas

1\. Sometimes routers will not let traffic leave and come right back in on the public side of the router. This is called “router hairpinning”. In that case, if both computers are actually behind the same router, you will have to fall back to using the internal IP address instead of the external IP address when connecting from the client to the server.

2\. Another important thing to know is that these port mapping entries in the routers can be deleted if they do not get used, so you should keep sending heartbeat packets from the game server to the master and from the game client to the game server to keep the connection alive.

3\. Ben Garney, when reviewing this post, mentioned that it is a good idea for the master server to hand out a key (or [nonce](http://en.wikipedia.org/wiki/Cryptographic_nonce)) to the game server and clients that can be used to verify that the client is connecting to the game server it thinks it is connecting to. This idea is discussed further in http://www.brynosaurus.com/pub/net/p2pnat/.

4\. There is a type of NAT router for which this technique will not work. It’s called a symmetric NAT router. Unfortunately there is no way to get any kind of NAT traversal working with a symmetric NAT router and you will have to use port forwarding or a relay server to forward all traffic. Fortunately, most routers do  not use symmetric NAT.

Finally, for a more detailed examination of NAT punch-through, I highly recommend this paper: <http://www.brynosaurus.com/pub/net/p2pnat/>. If I had found this paper, which has some really great diagrams, before writing this blog post, I might not have bothered to write it in the first place!

Resources:

[http://www.brynosaurus.com/pub/net/p2pnat/](http://www.brynosaurus.com/pub/net/p2pnat/)  
[http://www.mindcontrol.org/~hplus/nat-punch.html](http://www.mindcontrol.org/~hplus/nat-punch.html)  
[http://www.raknet.net/raknet/manual/natpunchthrough.html](http://www.raknet.net/raknet/manual/natpunchthrough.html)
