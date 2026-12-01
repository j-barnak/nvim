# Learn Docker, from the beginning, part V

![](https://cdn-images-1.medium.com/max/800/1*Vju_axcWsgxsBCRf3527Dw.jpeg)

Follow me on [Twitter](https://twitter.com/chris_noring), happy to take your suggestions on topics or improvements /Chris

This article is part of a series:

- [Docker — from the beginning part I](https://dev.to/softchris/docker---from-the-beginning-part-i-28c6https://dev.to/softchris/docker---from-the-beginning-part-i-28c6), this covers why Docker, the basic concepts and the commands we need to manage things like images and containers.

- [Docker — from the beginning, Part II](https://dev.to/softchris/docker-from-the-beginning---part-ii-5g8n), this is about Volumes and how we can use volumes to persist data but also how we can turn our development environment into a Volume and make our development experience considerably better

- [Docker — from the beginning, Part III](https://softchris.github.io/pages/docker-three.html), this is about how to deal with Databases, putting them into containers and how to make containers talk to other containers using legacy linking but also the new standard through networks

- [Docker — from the beginning, Part IV](https://softchris.github.io/pages/docker-four.html), Part IV, this is how we manage more than one service using Docker Compose ( this is 1/2 part on Docker Compose)

- Docker - from the beginning, Part V, **we are here**

We will keep working on our project introduced in Part IV and in doing so we will showcase more Docker Compose features and essentially build out our project to cover everything you might possibly need.

In this part, we will cover:

- **Environment variables** , now we have covered those in previous parts so this is mostly about how we set them in Docker Compose
- **Volumes** , same thing with volumes, this has been covered in previous articles even though we will mention their use and how to work with them with Docker Compose
- **Networks and Databases** , finally we will cover Databases and Networks, this part is a bit tricky but hopefully, we managed to explain it thoroughly

If you at any point should feel confused here is the repo this article is based on:

> [https://github.com/softchris/docker-compose-experiments](https://github.com/softchris/docker-compose-experiments)

## Resources

Using Docker and containerization is about breaking apart a monolith into microservices. Throughout this series, we will learn to master Docker and all its commands. Sooner or later you will want to take your containers to a production environment. That environment is usually the Cloud. When you feel you've got enough Docker experience have a look at these links to see how Docker can be used in the Cloud as well:

- [Containers in the Cloud](https://docs.microsoft.com/en-gb/azure/containers/?wt.mc_id=academic-0000-chnoring) Great overview page that shows what else there is to know about containers in the Cloud
- [Deploying your containers in the Cloud](https://docs.microsoft.com/en-gb/azure/container-instances/container-instances-tutorial-prepare-app?wt.mc_id=academic-0000-chnoring) Tutorial that shows how easy it is to leverage your existing Docker skill and get your services running in the Cloud
- [Creating a container registry](https://docs.microsoft.com/en-gb/azure/container-instances/container-instances-tutorial-prepare-acr?wt.mc_id=academic-0000-chnoring) Your Docker images can be in Docker Hub but also in a Container Registry in the Cloud. Wouldn't it be great to store your images somewhere and actually be able to create a service from that Registry in a matter of minutes?

## Environment variables

One of the things I’ve shown you in previous articles is how we can specify environment variables. Now variables can be set in the `Dockerfile` but we can definitely set them on the command line and thereby also in Docker Compose and specifically in `docker-compose.yaml`:

``` docker
// docker-compose.yaml

version: '3'
services:
 product-service:
   build:
     context: ./product-service
   ports:
     - "8000:3000"
   environment:  
     - test=testvalue 
 inventory-service:
   build:
     context: ./inventory-service
   ports:
   - "8001:3000"
```

Above we are creating an environment variable by defining environment followed by `-test=testvalue`, which means we create the variable test with value, `testvalue`.

```
// docker-compose.yaml

version: '3'
services:
  product-service:
    build:
      context: ./product-service
    ports:
      - "8000:3000"
    environment:
      - test=testvalue
    volumes:  
      - type: bind  
      source: ./product-service  
      target: /app  
  inventory-service:
    build:
      context: ./inventory-service
    ports:
      - "8001:3000"
    volumes:
      - my-volume:/var/lib/data

volumes:
  my-volume:
```

The new addition is added to the `product-service`. We can see that we are specifying a volumes command with one entry. Let’s break down that entry:

- **type: bind** , this creates a so-called [*bind mount*](https://docs.docker.com/storage/bind-mounts/), a type of volume more fit for purpose of syncing files between your local directory and your container
- **source** , this is simply where your files are, as you can see we are pointing out `./product-service`. This means that as soon as we change a file under that directory Docker will pick up on it.
- **target** , this is the directory in the container, source and target will now be in sync we do a change in source, the same change will happen to target

##Networks and databases

![](https://cdn-images-1.medium.com/max/575/1*Ons95kxrJQd3lbF9XzKscg.gif)

So in Docker compose version 2 there used to be an alternative where we could check for a service’s health, if health was good we could process to spin up our container. It looked like so:

```
depends_on:
 db:
   condition: service_healthy
```

This meant that we could wait for a database to initialize fully. This was not to last though, in version 3 this option is gone. Here is doc page that explains why, [control startup and shutdown order](https://docs.docker.com/compose/startup-order/). The gist of it is that now it’s up to us to find out when our database is done and ready to connect to. Docker suggests several scripts for this:

- [wait-for-it](https://github.com/vishnubob/wait-for-it)
- [dockerize](https://github.com/jwilder/dockerize)
- [wait-for](https://github.com/Eficode/wait-for)

```
// init.sql

CREATE DATABASE IF NOT EXISTS Products;

# create tables here
# add seed data inserts here
```

As you can see it doesn’t contain much for the moment but we can definitely expand it, which is important.

## Summary

We have now come full circle in this series, we have explained everything from the beginning. The basic concepts, the core commands, how to deal with volumes and databases and also how to be even more effective with Docker Compose. This series will continue of course and go deeper and deeper into Docker but this should hopefully take you a bit on the way. Thanks for reading this far.
