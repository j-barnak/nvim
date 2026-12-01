# Learn Docker, from the beginning, part I

Follow me on [Twitter](https://twitter.com/chris_noring), happy to take your suggestions on topics or improvements /Chris

This article is part of a series:

- Docker — from the beginning part I, we are here.
- [Docker — from the beginning, Part II](https://softchris.github.io/pages/docker-two.html), this is about Volumes and how we can use volumes to persist data but also how we can turn our development environment into a Volume and make our development experience considerably better
- [Docker — from the beginning, Part III](https://softchris.github.io/pages/docker-three.html), this is about how to deal with Databases, putting them into containers and how to make containers talk to other containers using legacy linking but also the new standard through networks
- [Docker — from the beginning, Part IV](https://softchris.github.io/pages/docker-four.html), Part IV, this is how we manage more than one service using Docker Compose ( this is 1/2 part on Docker Compose)
- [Docker - from the beginning, Part V](https://softchris.github.io/pages/docker-five.html), this part is the second and concluding part on Docker Compose where we cover Volumes, Environment Variables and working with Databases and Networks

Now there are a ton of articles out there for Docker but I struggle with the fact that none of them are really thorough and explains what goes on, or rather that’s my impression, feel free to disagree 😃. I should say I’m writing a lot of these articles for me and my own understanding and to have fun in the process 😃. I also hope that it can be useful for you as well.

So I decided to dig relatively deep so that you all hopefully might benefit. TLDR, this is the first part in a series of articles on Docker, this part explains the basics and the reason I think you should use Docker.

> This article really is Docker from the beginning, I assume no pre-knowledge, **I assume nothing**. Enjoy 😃

![alt text](https://thepracticaldev.s3.amazonaws.com/i/eraje0glxkytubhnw6cj.jpg)

## Docker in action

Ok, so we covered what Docker is and some benefits. We also understood that the thing that eventually runs my application is called a `container`. But how do we get there? Well, we start out with a description file, called a `Dockerfile`. In this `Dockerfile`, we specify everything we need in terms of OS, environment variables and how to get our application in there.

Now we will jump in at the deep end. We will build an app and *Dockerize* it, so we will have our app running inside of a container, isolated from the outside world but reachable on ports that we explicitly open up.

We will take the following steps:

- **create an application**, we will create a Node.js Express application, which will act as a REST API.
- **create a Dockerfile**, a text file that tells Docker how to build our application
- **build an image**, the pre-step to having our application up and running is to first create a so-called Docker image
- **create a container**, this is the final step in which we will see our app up and running, we will create a container from a Docker image

### Creating our app

We will now create an Express Node.js project and it will consist of the following files:

- **app.js**, this is the file that spins up our REST
- **package.json**, this is the manifest file for the project, here we will see all the dependencies like express but we will also declare a script start so we can easily start our application
- **Dockerfile**, this is a file we will create to tell Docker how to Dockerize our application

To generate our `package.json` we just place ourselves in the projects directory and type:

> npm init -y

This will produce the package.json file with a bunch of default values.

Then we should add the dependencies we are about to use, which is the library `express` , we install it by typing like this:

> npm install express —-save

### Let’s add some code

Now when we have done all the prework with generating a package.json file and installing dependencies, it’s time to add the code needed for our application to run, so we add the following code to `app.js`:

``` js
// app.js
const express = require('express')

const app = express()

const port = 3000

app.get('/', (req, res) => res.send('Hello World!'))

app.listen(port, () => console.log(`Example app listening on port ${port}!`))
```

We can try and run this application by typing:

> node app.js

Going to a web browser on `http://localhost:3000` we should now see:

![alt text](https://thepracticaldev.s3.amazonaws.com/i/i8v19k34qntqsoxsh0vq.png)

Ok so that works, good 😃

> One little comment though, we should take note of the fact that we are assigning the port to 3000 when we later create our Dockerfile.

### Creating a Dockerfile

So the next step is creating our Dockerfile. Now, this file acts as a manifest but also as a build instruction file, how to get our app up and running. Ok, so what is needed to get the app up and running? We need to:

- **copy** all app files into the docker container
- **install** dependencies like express
- **open up a port**, in the container that can be accessed from the outside
- **instruct**, the container how to start our app

In a more complex application, we might need to do things like setting environment variables or set credentials for a database or run a database seed to populate the database and so on. For now, we only need the things we specified in our bullet list above. So let’s try to express that in our Dockerfile:

```
# Dockerfile

FROM node:latest

WORKDIR /app

COPY . .

RUN npm install

EXPOSE 3000

ENTRYPOINT ["node", "app.js"]
```

Let’s break the above commands down:

## Improving our set up with Environment Variables

Ok, so we’ve learned how to build our Docker image, we’ve learned how to run a container and thereby our app inside of it. However, we could be handling the part with PORT a bit nicer. Right now we need to keep track of the port we start the `express` server with, inside of our app.js , to make sure this matches what we write in the Dockerfile. It shouldn’t have to be that way, it’s just static and error-prone.

To fix it we could introduce an environment variable. This means that we need to do two things:

- **add** an environment variable to the Dockerfile
- **read** from the environment variable in app.js

###Add an environment variable For this we need to use the command ENV, like so:

> ENV PORT=3000

Let’s add that to our Dockerfile so it now looks like so:

```
FROM node:latest

WORKDIR /app

COPY . .

ENV PORT=3000

RUN npm install

EXPOSE 3000

ENTRYPOINT ["node", "app.js"]
```
