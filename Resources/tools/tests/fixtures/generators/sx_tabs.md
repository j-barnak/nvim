# Sphinx Tabs

## Basic Tabs

All *sphinx-tabs* use the *tabs* directive to define a tab set. Basic tabs are added using the *tab* directive, which takes the tab’s label as an argument:

``` rst
.. tabs::

   .. tab:: Apples

      Apples are green, or sometimes red.

   .. tab:: Pears

      Pears are green.

   .. tab:: Oranges

      Oranges are orange.
```

These will appear as:

**Apples**

Apples are green, or sometimes red.

**Pears**

Pears are green.

**Oranges**

Oranges are orange.

The contents of each tab can be displayed by clicking on the tab that you wish to show. Clicking on the tab that is currently open will hide the tab’s content, leaving only the tab set labels visible.

Alternatively, tab sets can be focused using `Tab`. The `Left` `Arrow` and `Right` `Arrow` keys can then be used to navigate across the tab set and `Enter` can be used to select a tab.

## Nested Tabs

Tabs can be nested inside one another:

``` rst
.. tabs::

   .. tab:: Stars

      .. tabs::

         .. tab:: The Sun

            The closest star to us.

         .. tab:: Proxima Centauri

            The second closest star to us.

         .. tab:: Polaris

            The North Star.

   .. tab:: Moons

      .. tabs::

         .. tab:: The Moon

            Orbits the Earth

         .. tab:: Titan

            Orbits Jupiter
```

Nested tabs appear as:

**Stars**

**The Sun**

The closest star to us.

**Proxima Centauri**

The second closest star to us.

**Polaris**

The North Star.

**Moons**

**The Moon**

Orbits the Earth

**Titan**

Orbits Jupiter

## Group Tabs

When multiple tab sets contain related content, the *group-tab* directive can be used to create group tabs:

``` rst
.. tabs::

   .. group-tab:: Linux

      Linux tab content - tab set 1

   .. group-tab:: Mac OSX

      Mac OSX tab content - tab set 1

   .. group-tab:: Windows

      Windows tab content - tab set 1

.. tabs::

   .. group-tab:: Linux

      Linux tab content - tab set 2

   .. group-tab:: Mac OSX

      Mac OSX tab content - tab set 2

   .. group-tab:: Windows

      Windows tab content - tab set 2
```

**Linux**

Linux tab content - tab set 1

**Mac OSX**

Mac OSX tab content - tab set 1

**Windows**

Windows tab content - tab set 1

**Linux**

Linux tab content - tab set 2

**Mac OSX**

Mac OSX tab content - tab set 2

**Windows**

Windows tab content - tab set 2

The tab selection in these groups is synchronised, so selecting the ‘Linux’ tab of one tab set will open the ‘Linux’ tab contents in all tab sets on the current page.

If permitted by the user’s browser, the last selected group tab will be remembered when changing page in the current session. As such, if any tabsets on the next page contain a tab with the same label it will be selected.
