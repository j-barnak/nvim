![Floppy disks](https://media.graphcms.com/resize=width:728,height:486,fit:clip/output=quality:70/auto_image/compress/oZgODehIQ66nMAw4EKtw)

## Synopsis

You walk into that fated patch of grass then a shiny Pikachu suddenly appears. But uh-oh, you only have five PokéBalls 😔. If only you had a way to save this moment in time!

### Memento Design Pattern

![](https://us-east-1.graphassets.com/AQCULhpXqR4ORhEGqTS46z/EwRglaESuKb5VZyjoklW)

[Memento](https://refactoring.guru/design-patterns/memento) is a behavioral design pattern that allows the saving and restoration of an object's state without revealing the internal details of its implementation.

For us, each component is an **originator** that contains a nested class to represent its **memento/snapshot**. The **caretaker** represents the emulator that controls the creation and restoration of snapshots.

### Shallow Copying

![](https://us-east-1.graphassets.com/AQCULhpXqR4ORhEGqTS46z/resize=w:265,h:274,fit:crop/auto_image/compress/OmBYFsuoScixnVeEmB1r)

Shallow copying means copying an object reference, and the cloned object points to the original object.

Imagine you have a backend service with `Customers` and periodically create customer backups.

**Customer.java**

``` java
public class Customer {
  int[] orderNumbers;
  String name;
  int age;

  // Shallow copying
  public Customer(int[] orderNumbers, String name, int age) {
    this.orderNumbers = orderNumbers;
    this.name = name;
    this.age = age;
  }
}
```

**Create a customer backup**

``` java
// Creating a customer
int[] orders = [12, 3, 1];
String name = "Naruto Uzamaki";
int age = 16;

Customer customer = new Customer(orders, name, age);

// Creating a customer backup
Customer customerBackup = new Customer(customer.orderNumbers, customer.name,
 customer.age);
```

### Deep Copying / Defensive Copying

![](https://us-east-1.graphassets.com/AQCULhpXqR4ORhEGqTS46z/resize=w:265,h:274,fit:crop/auto_image/compress/Th1dNg3RNSC2Nd4EzGJw)

## Save State / Snapshot Design

Studying the memento pattern, we learn that the **originator** creates **snapshots** that contain internal attributes. In our case, the originator represents a component.

We define an **interface** to expose methods for creating and restoring snapshots to share functionality. Each component has a unique snapshot class, so we introduce the generic type `<T>` for representing the snapshot.

**Snapshotable.java**

``` java
public interface Snapshotable<T> {
  T createSnapshot();
  boolean restoreSnapshot(T snapshot);
}
```
