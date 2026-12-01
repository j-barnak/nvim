# Code blocks

## Code title

You can add a title to the code block by adding a `title` key after the language (leave a space between them).

```` md
```jsx title="/src/components/HelloCodeTitle.js"
function HelloCodeTitle(props) {
  return <h1>Hello, {props.name}</h1>;
}
```
````

**/src/components/HelloCodeTitle.js**

``` jsx
function HelloCodeTitle(props) {
  return <h1>Hello, {props.name}</h1>;
}
```

## Line numbering

You can enable line numbering for your code block by using `showLineNumbers` key within the language meta string (don't forget to add space directly before the key).

```` md
```jsx showLineNumbers
import React from 'react';

export default function MyComponent(props) {
  return <div>Foo</div>;
}
```
````

``` jsx
import React from 'react';

export default function MyComponent(props) {
  return <div>Foo</div>;
}
```

By default, the counter starts at line number 1. It's possible to pass a custom counter start value to split large code blocks for readability:

```` md
```jsx showLineNumbers=3
export default function MyComponent(props) {
  return <div>Foo</div>;
}
```
````

``` jsx
export default function MyComponent(props) {
  return <div>Foo</div>;
}
```

## Interactive code editor

(Powered by [React Live](https://github.com/FormidableLabs/react-live))

You can create an interactive coding editor with the `@docusaurus/theme-live-codeblock` plugin. First, add the plugin to your package.

**npm**

``` bash
npm install --save @docusaurus/theme-live-codeblock
```

**Yarn**

``` bash
yarn add @docusaurus/theme-live-codeblock
```

**pnpm**

``` bash
pnpm add @docusaurus/theme-live-codeblock
```

**Bun**

``` bash
bun add @docusaurus/theme-live-codeblock
```

You will also need to add the plugin to your `docusaurus.config.js`.

``` js
export default {
  // ...
  themes: ['@docusaurus/theme-live-codeblock'],
  // ...
};
```

To use the plugin, create a code block with `live` attached to the language meta string.

```` md
```jsx live
function Clock(props) {
  const [date, setDate] = useState(new Date());

  useEffect(() => {
    const id = setInterval(() => {
      setDate(new Date());
    }, 1000);
    return () => clearInterval(id);
  }, []);

  return <h2>It is {date.toLocaleTimeString()}.</h2>;
}
```
````

The code block will be rendered as an interactive editor. Changes to the code will reflect on the result panel live.

**Live Editor**

``` tsx
function Clock(props) {
  const [date, setDate] = useState(new Date());

  useEffect(() => {
    const id = setInterval(() => {
      setDate(new Date());
    }, 1000);
    return () => clearInterval(id);
  }, []);

  return <h2>It is {date.toLocaleTimeString()}.</h2>;
}
```

### Imports

> [!WARNING] react-live and imports
> It is not possible to import components directly from the react-live code editor, you have to define available imports upfront.

By default, all React imports are available. If you need more imports available, swizzle the react-live scope:

**npm**

``` bash
npm run swizzle @docusaurus/theme-live-codeblock ReactLiveScope -- --eject
```

**Yarn**

``` bash
yarn swizzle @docusaurus/theme-live-codeblock ReactLiveScope --eject
```

**pnpm**

``` bash
pnpm run swizzle @docusaurus/theme-live-codeblock ReactLiveScope --eject
```

**Bun**

``` bash
bun run swizzle @docusaurus/theme-live-codeblock ReactLiveScope --eject
```

**src/theme/ReactLiveScope/index.js**

``` jsx
import React from 'react';

const ButtonExample = (props) => (
  <button
    {...props}
    style={{
      backgroundColor: 'white',
      color: 'black',
      border: 'solid red',
      borderRadius: 20,
      padding: 10,
      cursor: 'pointer',
      ...props.style,
    }}
  />
);

// Add react-live imports you need here
const ReactLiveScope = {
  React,
  ...React,
  ButtonExample,
};

export default ReactLiveScope;
```

The `ButtonExample` component is now available to use:

**Live Editor**

``` tsx
function MyPlayground(props) {
  return (
    <div>
      <ButtonExample onClick={() => alert('hey!')}>Click me</ButtonExample>
    </div>
  );
}
```

### Imperative Rendering (noInline)

The `noInline` option should be used to avoid errors when your code spans multiple components or variables.

```` md
```jsx live noInline
const project = 'Docusaurus';

const Greeting = () => <p>Hello {project}!</p>;

render(<Greeting />);
```
````

Unlike an ordinary interactive code block, when using `noInline` React Live won't wrap your code in an inline function to render it.

You will need to explicitly call `render()` at the end of your code to display the output.

**Live Editor**

``` tsx
const project = "Docusaurus";

const Greeting = () => (
  <p>Hello {project}!</p>
);

render(
  <Greeting />
);
```
