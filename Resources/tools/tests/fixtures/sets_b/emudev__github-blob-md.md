# How to Build a Compute Rasterizer with WebGPU

This is a step by step guide for building a rasterizer using WebGPU compute shaders. This guide assumes you know (1) some computer graphics fundamentals (how to use a model view projection matrix etc) and (2) how to set up a basic WebGPU program.

This is a great "first big WebGPU project" because it covers many of the new features introduced by WebGPU: storage buffers, compute shaders, and atomic operations.

The final result will be a renderer that can take a list of triangles from a simple glTF model and draw them with shading based on distance to the camera.

[![](https://github.com/OmarShehata/webgpu-compute-rasterizer/raw/main/media/rotating-model.gif)](https://github.com/OmarShehata/webgpu-compute-rasterizer/blob/main/media/rotating-model.gif)

## Why build a rasterizer with compute shaders?

And going beyond performance, **what other unique visualization/stylized techniques can this enable?** Below are a few ideas I explored while working on this guide.

(1) You can interpolate between smooth & flat shading within the same model. Here the triangles go from smooth to flat shading as they move across the screen:

*Video:* [flat-to-smooth.mp4](https://private-user-images.githubusercontent.com/1711126/145685335-f91aac91-b4bc-4038-b159-bb3a66f19603.mp4)

## Step 0 - Basic compute shader rendering

In this step we'll setup the starter code and walk through how it works. This will be a basic WebGPU scene where a compute pass fills a color buffer, and a render pass draws it to the screen.

*Note: At this step there's nothing rasterization-specific about this code. It can be used as a starting template for any other compute-based rendering techniques, like ray tracing.*

1.  Clone or download the branch [step-0](https://github.com/OmarShehata/webgpu-compute-rasterizer/tree/step-0).
2.  Run `npm install` and `npm run dev`
3.  Open [http://localhost:3000/](http://localhost:3000/) in a browser that supports WebGPU.

You should see a black screen.

4.  Just to confirm everything is working, try changing the color to red by opening up `shaders/computeRasterizer.wgsl`. Change the first component in the `main` function to `255u`:

``` wgsl
outputColorBuffer.values[index + 0u] = 255u;
```

It should automatically update when you save the file.

#### Overall structure

- `src/main.js` is the entry point.
- The `init` function sets up the WebGPU context and creates two passes:

``` js
const { addComputePass, outputColorBuffer } = createComputePass(presentationSize, device);
const { addFullscreenPass } = createFullscreenPass(presentationFormat, device, presentationSize, outputColorBuffer);
```

- `addComputePass` and `addFullscreenPass` are called every frame to push their commands to the WebGPU command encoder.
- `addComputePass` will fill a storage buffer called `outputColorBuffer`.
- `addFullscreenPass` will take that storage buffer and draw its pixels to the screen.

#### The fullscreen pass

- Inside `createFullscreenPass` we create (1) the bind group & layout, (2) the render pipeline (3) the shader modules, and (4) the commands needed to draw to the screen.
- Both the vertex and fragment shaders are in `shaders/fullscreenQuad.wgsl`.
- The full screen quad shader code is adapted from this [WebGPU sample code](https://austin-eng.com/webgpu-samples/samples/imageBlur#../../shaders/fullscreenTexturedQuad.wgsl). It draws a fullscreen quad using two triangles whose vertices are harcoded in the vertex shader.
- To draw the pixels to the screen, we need to get the location of the current pixel. This is done using the built-in variable `position` in the fragment shader.
  - See [built in variables](https://www.w3.org/TR/WGSL/#builtin-variables) in the WGSL spec.
  - This is essentially the equivalent of `gl_Position` in OpenGL.
  - It's declared in the constructor for the fragment shader as shown below.

``` wgsl
fn frag_main(@builtin(position) coord: vec4<f32>) -> @location(0) vec4<f32> {
```

- Note that this means it'll run more times than there are pixels, since we are rounding up.
  - It may be beneficial to add a check to ensure those extra threads early return, but this didn't cause any issues for me.
- The compute program is in `shaders/computeRasterizer.wgsl`. It fills all the pixels with a single color.

For more on WebGPU compute shader basics, see [https://web.dev/gpu-compute/](https://web.dev/gpu-compute/).
