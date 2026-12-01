# Standard Library Views

Learn how to create and use views in C++ using examples from `std::views`

When we have a collection of data, it is often useful to be able to create and work on subsets or derivatives of that data. For example, let's imagine we have a large collection of `User` objects in a `std::vector`.

Often, the tasks our program needs to perform will require filtering or processing the collection in some way. For example, we might need to act on:

- Only the subset of users that are online right now
- A random sample of users
- A collection that combines each `User` object with the `Organisation` object that the user is part of

We could create these aggregations using loops and other techniques we've already covered. But, if we do that, our aggregations fall out of date as soon as something changes in our original collection of users.

Instead, it is preferable to create an object that maintains its connection to the original data structure. Our new object just presents that collection differently. In C++ this new object would be a ***view.***

## Filtering Objects using a View

One of the most common use cases for views is to create a range that only includes a subset of the original collection based on some predicate function.

The standard library's `std::views::filter()` function can help us with this. We pass our range as the first argument and a predicate function as the second. Every object for which the predicate returns `true` is included in the view.

In this example, we create a view of only the odd numbers:

``` cpp
#include <iostream>
#include <ranges>
#include <vector>

int main() {
  std::vector Numbers { 1, 2, 3, 4, 5 };

  auto FilteredView {
    std::views::filter(Numbers, [](int i){
      return i % 2 == 1;
    })
  };

  for (const auto& Num : FilteredView) {
    std::cout << Num << ", ";
  }
}
```

``` text
1, 3, 5,
```

Below, we have a `Party` class, acting as a container for `Player` objects. Our class implements a `DeadPlayers()` method to give convenient access to just a subset of its elements:

``` cpp
#include <vector>
#include <iostream>
#include <ranges>
#include <print>

class Player {
public:
  Player(std::string Name, int Health) :
    mName(Name), mHealth(Health) {};

  bool isDead() const { return mHealth <= 0; }

  void Revive() {
    if (!isDead()) return;
    std::print("Reviving {}\n", GetName());
    mHealth = 1;
  }
  std::string GetName() const { return mName; }
  int GetHealth() const { return mHealth; }

private:
  std::string mName;
  int mHealth;
};

class Party {
 public:
  void Log() {
    for (const auto& P : Players) {
      std::print("[{}] {}\n",
        P.GetHealth(), P.GetName());
    }
    std::cout << '\n';
  }

  void Revive() {
    for (auto& P : DeadPlayers()) {
      P.Revive();
    }
    std::cout << '\n';
  }

private:
  auto DeadPlayers() {
    return std::views::filter(
      Players, &Player::isDead);
  }

  std::vector<Player> Players{
    Player{"Legolas", 0},
    Player{"Gimli", 100},
    Player{"Gandalf", 0}
  };
};

int main() {
  Party Players;
  Players.Log();
  Players.Revive();
  Players.Log();
}
```

``` text
[0] Legolas
[100] Gimli
[0] Gandalf

Reviving Legolas
Reviving Gandalf

[1] Legolas
[100] Gimli
[1] Gandalf
```

### Isn't `|` a Bitwise Operator?

In the previous course, we introduced `|` as the "bitwise OR" operator. However, we've also seen how types are free to associate any behavior they want with any operator. Therefore, which operator a specific behavior is implemented under is more about API design, rather than any technical constraint.

Function composition is a fairly common requirement, where the output of one function becomes the input of another. For example:

``` cpp
FunctionC(
  FunctionB(
    FunctionA(Input)
  )
);
```

Many functional programming languages have the concept of a *pipeline operator*, which makes code like this easier to read and write.

Pipeline operators often use `|>` as their syntax. In many functional programming languages, such as Elixir, R, and F#, the previous expression could be written instead as:

``` cpp
Input
|> FunctionA
|> FunctionB
|> FunctionC
```

The views library was inspired by this design. However, the C++ language doesn't support this syntax and doesn't have a `|>` operator to overload.

The closest this design could be implemented without updating the language involved having the functions return a type that overloads the `|` operator, thereby enabling syntax like this:

``` cpp
FunctionA(Input)
| FunctionB
| FunctionC
```

There are [proposals to add a pipeline operator to the C++ language](https://www.open-std.org/jtc1/sc22/wg21/docs/papers/2022/p2672r0.html) in the future.

We cover tuples in more detail here:

> **Tuples and `std::tuple`**
>
> A guide to tuples and the `std::tuple` container, allowing us to store objects of different types.
>
> [View Related Lesson](https://www.studyplan.dev/pro-cpp/tuple)

## Range Factories

Some views can be created without requiring an underlying container. These are called ***range factories,*** as they can generate views (which are ranges) algorithmically.

### Example: `std::views::iota()`

Iota is the 9th letter of the Greek alphabet, $\iota$, and in programming contexts, is sometimes used to refer to a sequence of incrementing integers, e.g., $1, 2, 3, 4, 5$

The second argument is optional, thereby creating an ***unbounded view***.

``` cpp
#include <iostream>
#include <ranges>

int main() {
  // Infinite loop
  for (int x : std::views::iota(1)) {
    std::cout << x << ", ";
  }
}
```

## Summary

In this lesson, we explored how ***views*** offer a powerful, efficient way to work with data ranges without owning or copying them. Through various examples, we demonstrated how views can be used to create subsets, perform transformations, and compose complex data processing pipelines with minimal overhead.

### Main Points Learned

- The concept of views in C++ and their advantage of not owning data, allowing for efficient data manipulation.
- How to create views using standard library utilities such as `std::views::take`.
- Understanding that views are ranges themselves and can be used with range-based for loops and algorithms.
- The non-owning nature of views means changes to the original data or through the view are reflected across both.
- The use of `std::views::filter` to create views that only include elements matching a predicate function.
- Composition of views using the pipe operator `|` to build more complex data processing operations.
- Introduction to range factories like `std::views::iota` for generating sequences of numbers without a backing container.
- The concept of zip views with `std::views::zip` for combining multiple ranges into a single view where elements are tuples of elements from each input range.
