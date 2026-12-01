# Textures and Extension Libraries

![Textures and Extension Libraries screenshot](https://lazyfoo.net/tutorials/SDL3/02-textures-and-extension-libraries/preview.png)

In this tutorial we'll be rendering with textures instead of surfaces because textures are hardware accelerated and therefore faster to render. We'll also be loading PNG files using SDL_image.

``` cpp
/* Headers */
//Using SDL, SDL_image, and STL string
#include <SDL3/SDL.h>
#include <SDL3/SDL_main.h>
#include <SDL3_image/SDL_image.h>
#include <string>
```

For this tutorial we'll be using the SDL_image extension library. Make sure to reuse your SDL3 project (otherwise you'll have to set it up again for a new SDL3 project) and download and install SDL_image much like you did with SDL3.

Also, from now on we will not be covering the entire source code, just highlighting the pieces relevant to the lesson.

``` cpp
/* Class Prototypes */
class LTexture
{
public:
    //Initializes texture variables
    LTexture();

    //Cleans up texture variables
    ~LTexture();

    //Loads texture from disk
    bool loadFromFile( std::string path );

    //Cleans up texture
    void destroy();

    //Draws texture
    void render( float x, float y );

    //Gets texture attributes
    int getWidth();
    int getHeight();
    bool isLoaded();

private:
    //Contains texture data
    SDL_Texture* mTexture;

    //Texture dimensions
    int mWidth;
    int mHeight;
};
```

Here is our lazy texture class which will be wrapping the [SDL_Texture](https://wiki.libsdl.org/SDL3/SDL_Texture) class. We have our constructor and destructors, `loadFromFile` which will load the image and `destroy` which will free the texture when we're done with it. The `render` function will draw the image at the specified position. The `getWidth`/`getHeight` and `isLoaded` functions get the image attributes.

In terms of data members `mTexture` (which starts with m because it's a member variables much like how global variables start with a g) hold the texture data and `mWidth` and `mWidth` holds the dimensions.
