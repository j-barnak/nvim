30 Nov 2016

# Interpolating in a Triangle

------------------------------------------------------------------------

Let's say we have a triangle. Maybe something like this:

*[diagram]*

Furthermore, let's say that each vertex (corner) has an associated value of some sort. For example: assume each vertex has an associated color. Perhaps we have:

- Vertex 1 is red
- Vertex 2 is green
- Vertex 3 is purple

*[diagram]*

Given an arbitrary point, `P`, inside of the triangle, how do we define its color?

*[diagram]*

We can figure the distance from `P` to each vertex by using the [Pythagorean theorem](https://en.wikipedia.org/wiki/Pythagorean_theorem).

$$Distance_{v1} = \sqrt{(X_{v1} - P_{x})^2 + (Y_{v1} - P_{y})^2}$$

$$Distance_{v2} = \sqrt{(X_{v2} - P_{x})^2 + (Y_{v2} - P_{y})^2}$$

$$Distance_{v3} = \sqrt{(X_{v3} - P_{x})^2 + (Y_{v3} - P_{y})^2}$$

Now we can define our color as a weighted average:

$$Color_{p} = \frac{W_{v1} Color_{v1} + W_{v2} Color_{v2} + W_{v3} Color_{v3}} {W_{v1} + W_{v2} + W_{v3}}$$
