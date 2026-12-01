# Multiple Inheritance and Virtual Base Classes

A guide to multiple inheritance in C++, including its common problems and how to solve them

In the introductory course, we covered inheritance, which allows us to declare a class as a child of another class. In the following example, `Human` inherits from `Character`:

``` cpp
class Character {};
class Human : public Character{};
```

C++ supports multiple inheritance. This allows our classes to have multiple base classes. We separate base classes using a comma:

``` cpp
class Human {};

class Elf {};

class HalfElf : public Human, public Elf {};
```

With this setup, any `HalfElf` object will inherit the functions and variables of both the `Human` and `Elf` class.

Multiple inheritance sounds like a powerful concept, but it has some problems. Two of the most immediate ones are ***naming conflicts*** and ***the diamond problem***, which we'll cover next.

## Naming Conflicts

There are two common ways we specify which variable or function we want to use:

- Through the scope resolution operator, `::`
- through a call to `static_cast`

The following example demonstrates both:

``` cpp
#include <iostream>

class Human {
public:
  int Agility{8};
};

class Elf {
public:
  int Agility{10};
};

class HalfElf : public Human, public Elf {};

int main(){
  HalfElf Elrond;
  std::cout << "Elrond Agility (Human): "
    << Elrond.Human::Agility;
  std::cout << "\nElrond Agility (Elven): "
    << static_cast<Elf&>(Elrond).Agility;
}
```

``` text
Elrond Agility (Human): 8
Elrond Agility (Elven): 10
```

## The Diamond Problem

The second issue that can occur with multiple inheritance is the so-called ***diamond problem***.

This happens when a class inherits the same base class multiple times, through different paths. It's called the diamond problem, because the simplest variation of it involves a class inheriting from two classes, and each of those classes inheriting from the same base class.

This creates a class hierarchy that looks like a diamond:

![Diagram illustrating the diamond problem](https://www.studyplan.dev/_next/image?url=https%3A%2F%2Fryanm-sp2-chatstoragesta-chatreferencebucketab9aa-t2ucc5t2x724.s3.eu-west-1.amazonaws.com%2Fimages%2Fdiamond1.png&w=3840&q=75)

The problem is, we are now inheriting from `Character` twice. The term "diamond" is somewhat misleading because our class hierarchy looks more like this:

![Diagram illustrating how the diamond problem is implemented](https://www.studyplan.dev/_next/image?url=https%3A%2F%2Fryanm-sp2-chatstoragesta-chatreferencebucketab9aa-t2ucc5t2x724.s3.eu-west-1.amazonaws.com%2Fimages%2Fdiamond2.png&w=3840&q=75)

We can still specify which `Agility` we want, by specifying the intermediate class, in the same way as before:

``` cpp
#include <iostream>

class Character {
public:
  Character(int Agility) : Agility{Agility}{}
  int Agility;
};

class Human : public Character {
public:
  Human() : Character(8){}
};

class Elf : public Character {
public:
  Elf() : Character(10){}
};

class HalfElf : public Human, public Elf {};

int main(){
  HalfElf Elrond;
  std::cout << "Elrond Agility (Human): "
    << Elrond.Human::Agility;
  std::cout << "\nElrond Agility (Elven): "
    << static_cast<Elf&>(Elrond).Agility;
}
```

``` text
Elrond Agility (Human): 8
Elrond Agility (Elven): 10
```

But, we rarely want to be inheriting the same class twice, so usually we want to do something else instead. Typically, we want `virtual` inheritance.

## Should I use Multiple Inheritance?

Even with virtual base classes, multiple inheritance is still quite messy and can lead to excessively complex class hierarchies. As such, it's generally something that should be used with caution.

Multiple inheritance is never necessary. There is always an alternative solution to implement any design. This is evidenced by the fact that many object-oriented programming languages don't support it, yet those languages are still used to create complex software.

If we are going to use multiple inheritance, it can be worth self-imposing some restrictions on how it is used. These restrictions can be designed to get most of the benefit while bypassing most of the problems.

The Google style guide, and many others, recommend the following:

> Multiple inheritance is permitted, but multiple implementation inheritance is strongly discouraged.
>
> — [Google Style Guide](https://google.github.io/styleguide/cppguide.html)

Using "non-implementation inheritance" refers to design patterns like ***interfaces*** and ***abstract classes***.

In C++, these design patterns are created using ***pure virtual functions***, which we'll introduce in the next lesson.

## Summary

In this lesson, we explored multiple inheritance, including the challenges of naming conflicts, the diamond problem, and how virtual base classes can resolve these issues.

### Key Takeaways

- C++ supports multiple inheritance, allowing a class to have more than one base class.
- Naming conflicts can occur with multiple inheritance, requiring explicit specification of which base class member to use.
- The diamond problem arises when a class inherits from two classes that both inherit from the same base class.
- Virtual inheritance is used to solve the diamond problem by ensuring a class inherits only one instance of a base class, even through multiple inheritance paths.
- Virtual base classes introduce a performance cost due to dynamic resolution.
- Multiple inheritance should be used with caution due to its complexity and potential for creating overly complex class hierarchies.
