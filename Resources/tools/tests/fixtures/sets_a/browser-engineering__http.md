# Downloading Web Pages

A web browser displays information identified by a URL. And the first step is to use that URL to connect to and download information from a server somewhere on the internet.

# Connecting to a Server

Browsing the internet starts with a URL, [Note: “URL” stands for “uniform resource locator”, meaning that it is a portable (uniform) way to identify web pages (resources) and also that it describes how to access those files (locator).] a short string that identifies a particular web page that the browser should visit.

```
http://example.org/index.html
```

- `http`: Scheme
- `example.org`: Hostname
- `/index.html`: Path

Figure 1: The syntax of URLs.

A URL has three parts (see Figure 1): the scheme explains *how* to get the information; the host name explains *where* to get it; and the path explains *what* information to get. There are also optional parts to the URL, like ports, queries, and fragments, which we’ll see later.

From a URL, the browser can start the process of downloading the web page. The browser first asks the local operating system (OS) to put it in touch with the *server* described by the *host name*. The OS then talks to a *Domain Name System* (DNS) server which converts [Note: You can use a DNS lookup tool like [nslookup.io](https://nslookup.io) or the `dig` command to do this conversion yourself.] a host name like `example.org` into a *destination IP address* like `93.184.216.34`. [Note: Today there are two versions of IP (Internet Protocol): IPv4 and IPv6. IPv6 addresses are a lot longer and are usually written in hexadecimal, but otherwise the differences don’t matter here.] Then the OS decides which hardware is best for communicating with that destination IP address (say, wireless or wired) using what is called a *routing table*, and then uses device drivers to send signals over a wire or over the air. [Note: I’m skipping steps here. On wires you first have to wrap communications in ethernet frames, on wireless you have to do even more. I’m trying to be brief.] Those signals are picked up and transmitted by a series of *routers* [Note: Or a switch, or an access point; there are a lot of possibilities, but eventually there is a router.] which each choose the best direction to send your message so that it eventually gets to the destination. [Note: They may also record where the message came from so they can forward the reply back.] When the message reaches the server, a connection is created. Anyway, the point of this is that the browser tells the OS, “Hey, put me in touch with `example.org`”, and it does.

On many systems, you can set up this kind of connection using the `telnet` program, like this: [Note: The “80” is the port, discussed below.]

```
telnet example.org 80
```

(Note: When you see a gray outline, it means that the code in question is an example only, and *not* actually part of our browser’s code.)

You might need to install `telnet`; it is often disabled by default. On Windows, [go to Programs and Features / Turn Windows features on or off](https://www.lifewire.com/what-is-telnet-2626026) in the Control Panel; you’ll need to reboot. When you run it, it’ll clear the screen instead of printing something, but other than that works normally. On macOS, you can use the `nc -v` command as a replacement for `telnet`:

```
nc -v example.org 80
```

The output is a little different but it works in the same way. On most Linux systems, you can install `telnet` or `nc` from the package manager, usually from packages called `telnet` and `netcat`.

You’ll get output that looks like this:

```
Trying 93.184.216.34...
Connected to example.org.
Escape character is '^]'.
```

This means that the OS converted the host name `example.org` into the IP address `93.184.216.34` and was able to connect to it. [Note: The line about escape characters is just instructions for using obscure `telnet` features.] You can now talk to `example.org`.

The URL syntax is defined in [RFC 3986](https://tools.ietf.org/html/rfc3986), whose first author is Tim Berners-Lee—no surprise there! The second author is Roy Fielding, a key contributor to the design of HTTP and also well known for describing the Representational State Transfer (REST) architecture of the web in his [Ph.D. thesis](https://ics.uci.edu/~fielding/pubs/dissertation/fielding_dissertation_2up.pdf), which explains how REST allowed the web to grow in a decentralized way. Today, many services provide “RESTful APIs” that also follow these principles, though there does seem to be [some confusion](https://twobithistory.org/2020/06/28/rest.html) about it.

The server’s response starts with the line in Figure 3.

```
HTTP/1.0 200 OK
```

- `HTTP/1.0`: HTTP Version
- `200`: Response Code
- `OK`: Response Description

Figure 3: Annotated first line of an HTTP response.

This tells you that the host confirms that it, too, speaks `HTTP/1.0`, and that it found your request to be “OK” (which has a numeric code of 200). You may be familiar with `404 Not Found`; that’s another numeric code and response, as are `403 Forbidden` or `500 Server Error`. There are lots of these codes, and they have a pretty neat organization scheme: [Note: The status text like `OK` can actually be anything and is just there for humans, not for machines.]

- the 100s are informational messages;
- the 200s mean you were successful;
- the 300s request follow-up action (usually a redirect);
- the 400s mean you sent a bad request;
- the 500s mean the server handled the request badly.

![Figure 4: An HTTP request and response pair are how a web browser gets web pages from a web server.](https://browser.engineering/im/http-request-2.gif)

Let’s start with parsing the URL. I’m going to make parsing a URL return a `URL` object, and I’ll put the parsing code into the constructor:

``` python
class URL:
    def __init__(self, url):
        # ...
```

The `__init__` method is Python’s peculiar syntax for class constructors, and the `self` parameter, which you must always make the first parameter of any method, is Python’s analog of `this` in C++ or Java.

Let’s start with the scheme, which is separated from the rest of the URL by `://`. Our browser only supports `http`, so let’s check that, too:

``` python
class URL:
    def __init__(self, url):
        self.scheme, url = url.split("://", 1)
        assert self.scheme == "http"
```

Naturally this won’t work if you’re offline. It also might not work if you’re behind a proxy, or in a variety of more complex networking environments. The workaround will depend on your setup—it might be as simple as disabling your proxy, or it could be much more complex.

Also note the `encode` call. When you send data, it’s important to remember that you are sending raw bits and bytes; they could form text or an image or video. But a Python string is specifically for representing text. The `encode` method converts text into bytes, and there’s a corresponding `decode` method that goes the other way. [Note: When you call `encode` and `decode` you need to tell the computer what *character encoding* you want it to use. This is a complicated topic. I’m using `utf8` here, which is a common character encoding and will work on many pages, but in the real world you would need to be more careful.] Python reminds you to be careful by giving different types to text and to bytes:

``` python
>>> type("text")
<class 'str'>
>>> type("text".encode("utf8"))
<class 'bytes'>
```

``` python
if __name__ == "__main__":
    import sys
    load(URL(sys.argv[1]))
```

The first line is Python’s version of a `main` function, run only when executing this script from the command line. The code reads the first argument (`sys.argv[1]`) from the command line and uses it as a URL. Try running this code on the URL `http://example.org/`:

``` sh
python3 browser.py http://example.org/
```

At this point you should be able to run your program on any web page. Here is what it should output for [a simple example](https://browser.engineering/examples/example1-simple.html):

```
    This is a simple
    web page with some
    text in it.
```

# Summary

This chapter went from an empty file to a rudimentary web browser that can:

- parse a URL into a scheme, host, port, and path;
- connect to that host using the `socket` and `ssl` libraries;
- send an HTTP request to that host, including a `Host` header;
- split the HTTP response into a status line, headers, and a body;
- print the text (and not the tags) in the body.

Yes, this is still more of a command-line tool than a web browser, but it already has some of the core capabilities of a browser.

# Outline

The complete set of functions, classes, and methods in our browser should look something like this:

``` python
class URL:
    def __init__(url)
    def request()
def show(body)
def load(url)
```

# Exercises

1-1 *HTTP/1.1*. Along with `Host`, send the `Connection` header in the `request` function with the value `close`. Your browser can now declare that it is using `HTTP/1.1`. Also add a `User-Agent` header. Its value can be whatever you want—it identifies your browser to the host. Make it easy to add further headers in the future.
