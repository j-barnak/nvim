Most of the time, a JavaScript application needs to work with information. Here are two examples:

1.  An online shop – the information might include goods being sold and a shopping cart.
2.  A chat application – the information might include users, messages, and much more.

Variables are used to store this information.

## A variable

A [variable](https://en.wikipedia.org/wiki/Variable_(computer_science)) is a “named storage” for data. We can use variables to store goodies, visitors, and other data.

To create a variable in JavaScript, use the `let` keyword.

The statement below creates (in other words: *declares*) a variable with the name “message”:

``` javascript
let message;
```

Now, we can put some data into it by using the assignment operator `=`:

``` javascript
let message;

message = 'Hello'; // store the string 'Hello' in the variable named message
```

The string is now saved into the memory area associated with the variable. We can access it using the variable name:

``` javascript
let message;
message = 'Hello!';

alert(message); // shows the variable content
```

> [!NOTE] var instead of let
> In older scripts, you may also find another keyword: `var` instead of `let`:
>
> ``` javascript
> var message = 'Hello';
> ```
>
> The `var` keyword is *almost* the same as `let`. It also declares a variable but in a slightly different, “old-school” way.
>
> There are subtle differences between `let` and `var`, but they do not matter to us yet. We’ll cover them in detail in the chapter [The old "var"](https://javascript.info/var).

## A real-life analogy

We can easily grasp the concept of a “variable” if we imagine it as a “box” for data, with a uniquely-named sticker on it.

For instance, the variable `message` can be imagined as a box labelled `"message"` with the value `"Hello!"` in it:

![](https://javascript.info/article/variables/variable.svg)

We can put any value in the box.

We can also change it as many times as we want:

``` javascript
let message;

message = 'Hello!';

message = 'World!'; // value changed

alert(message);
```

When the value is changed, the old data is removed from the variable:

![](https://javascript.info/article/variables/variable-change.svg)

We can also declare two variables and copy data from one into the other.

``` javascript
let hello = 'Hello world!';

let message;

// copy 'Hello world' from hello into message
message = hello;

// now two variables hold the same data
alert(hello); // Hello world!
alert(message); // Hello world!
```

> [!WARNING] Declaring twice triggers an error
> A variable should be declared only once.
>
> A repeated declaration of the same variable is an error:
>
> ``` javascript
> let message = "This";
>
> // repeated 'let' leads to an error
> let message = "That"; // SyntaxError: 'message' has already been declared
> ```
>
> So, we should declare a variable once and then refer to it without `let`.

## Variable naming

There are two limitations on variable names in JavaScript:

1.  The name must contain only letters, digits, or the symbols `$` and `_`.
2.  The first character must not be a digit.

> [!NOTE] Case matters
> Variables named `apple` and `APPLE` are two different variables.

> [!NOTE] Non-Latin letters are allowed, but not recommended
> It is possible to use any language, including Cyrillic letters, Chinese logograms and so on, like this:
>
> ``` javascript
> let имя = '...';
> let 我 = '...';
> ```
>
> Technically, there is no error here. Such names are allowed, but there is an international convention to use English in variable names. Even if we’re writing a small script, it may have a long life ahead. People from other countries may need to read it sometime.

> [!WARNING] Reserved names
> There is a [list of reserved words](https://developer.mozilla.org/en-US/docs/Web/JavaScript/Reference/Lexical_grammar#Keywords), which cannot be used as variable names because they are used by the language itself.
>
> For example: `let`, `class`, `return`, and `function` are reserved.
>
> The code below gives a syntax error:
>
> ``` javascript
> let let = 5; // can't name a variable "let", error!
> let return = 5; // also can't name it "return", error!
> ```

> [!WARNING] An assignment without use strict
> Normally, we need to define a variable before using it. But in the old times, it was technically possible to create a variable by a mere assignment of the value without using `let`. This still works now if we don’t put `use strict` in our scripts to maintain compatibility with old scripts.
>
> ``` javascript
> // note: no "use strict" in this example
>
> num = 5; // the variable "num" is created if it didn't exist
>
> alert(num); // 5
> ```
>
> This is a bad practice and would cause an error in strict mode:
>
> ``` javascript
> "use strict";
>
> num = 5; // error: num is not defined
> ```

### Uppercase constants

There is a widespread practice to use constants as aliases for difficult-to-remember values that are known before execution.

Such constants are named using capital letters and underscores.

For instance, let’s make constants for colors in so-called “web” (hexadecimal) format:

``` javascript
const COLOR_RED = "#F00";
const COLOR_GREEN = "#0F0";
const COLOR_BLUE = "#00F";
const COLOR_ORANGE = "#FF7F00";

// ...when we need to pick a color
let color = COLOR_ORANGE;
alert(color); // #FF7F00
```

Benefits:

- `COLOR_ORANGE` is much easier to remember than `"#FF7F00"`.
- It is much easier to mistype `"#FF7F00"` than `COLOR_ORANGE`.
- When reading the code, `COLOR_ORANGE` is much more meaningful than `#FF7F00`.

## Summary

We can declare variables to store data by using the `var`, `let`, or `const` keywords.

- `let` – is a modern variable declaration.
- `var` – is an old-school variable declaration. Normally we don’t use it at all, but we’ll cover subtle differences from `let` in the chapter [The old "var"](https://javascript.info/var), just in case you need them.
- `const` – is like `let`, but the value of the variable can’t be changed.

Variables should be named in a way that allows us to easily understand what’s inside them.
