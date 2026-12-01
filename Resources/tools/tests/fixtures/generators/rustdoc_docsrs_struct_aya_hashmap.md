# Struct aya::maps::hash_map::HashMap

[aya](https://docs.rs/aya/latest/aya/index.html)::[maps](https://docs.rs/aya/latest/aya/maps/index.html)::[hash_map](https://docs.rs/aya/latest/aya/maps/hash_map/index.html) · [Source](https://docs.rs/aya/latest/src/aya/maps/hash_map/hash_map.rs.html#34-37)

``` rust
pub struct HashMap<T, K, V> { /* private fields */ }
```

A hash map that can be shared between eBPF programs and user space.

## Minimum kernel version

The minimum kernel version required to use this feature is 3.19.

## Examples

``` rust
use aya::maps::HashMap;

let mut redirect_ports = HashMap::try_from(bpf.map_mut("REDIRECT_PORTS").unwrap())?;

// redirect port 80 to 8080
redirect_ports.insert(&80, &8080, 0);
// redirect port 443 to 8443
redirect_ports.insert(&443, &8443, 0);
```

## Implementations

### `impl<T: Borrow<MapData>, K: Pod, V: Pod> HashMap<T, K, V>`

[Source](https://docs.rs/aya/latest/src/aya/maps/hash_map/hash_map.rs.html#39-66)

#### `pub fn get(&self, key: &K, flags: u64) -> Result<V, MapError>`

[Source](https://docs.rs/aya/latest/src/aya/maps/hash_map/hash_map.rs.html#51-53)

Returns a copy of the value associated with the key.

#### `pub fn iter(&self) -> MapIter<'_, K, V, Self>`

[Source](https://docs.rs/aya/latest/src/aya/maps/hash_map/hash_map.rs.html#57-59)

An iterator visiting all key-value pairs in arbitrary order. The iterator item type is `Result<(K, V), MapError>`.

#### `pub fn keys(&self) -> MapKeys<'_, K>`

[Source](https://docs.rs/aya/latest/src/aya/maps/hash_map/hash_map.rs.html#63-65)

An iterator visiting all keys in arbitrary order. The iterator element type is `Result<K, MapError>`.

### `impl<T: BorrowMut<MapData>, K: Pod, V: Pod> HashMap<T, K, V>`

[Source](https://docs.rs/aya/latest/src/aya/maps/hash_map/hash_map.rs.html#77-87)

#### `pub fn insert(&mut self, key: &K, value: &V, flags: u64) -> Result<(), MapError>`

[Source](https://docs.rs/aya/latest/src/aya/maps/hash_map/hash_map.rs.html#79-81)

Inserts a key-value pair into the map.

#### `pub fn remove(&mut self, key: &K) -> Result<(), MapError>`

[Source](https://docs.rs/aya/latest/src/aya/maps/hash_map/hash_map.rs.html#84-86)

Removes a key from the map.

## Trait Implementations

### `impl<'a, T: Borrow<MapData>, K: Pod, V: Pod> IntoIterator for &'a HashMap<T, K, V>`

[Source](https://docs.rs/aya/latest/src/aya/maps/hash_map/hash_map.rs.html#68-75)

#### `type Item = Result<(K, V), MapError>`

[Source](https://docs.rs/aya/latest/src/aya/maps/hash_map/hash_map.rs.html#69)

The type of the elements being iterated over.

#### `type IntoIter = MapIter<'a, K, V, HashMap<T, K, V>>`

[Source](https://docs.rs/aya/latest/src/aya/maps/hash_map/hash_map.rs.html#70)

Which kind of iterator are we turning this into?

#### `fn into_iter(self) -> Self::IntoIter`

[Source](https://docs.rs/aya/latest/src/aya/maps/hash_map/hash_map.rs.html#72-74)

Creates an iterator from a value. [Read more](https://doc.rust-lang.org/nightly/core/iter/traits/collect/trait.IntoIterator.html#tymethod.into_iter)

### `impl<'a, K: Pod, V: Pod> TryFrom<&'a Map> for HashMap<&'a MapData, K, V>`

[Source](https://docs.rs/aya/latest/src/aya/maps/mod.rs.html#664-668)

#### `type Error = MapError`

[Source](https://docs.rs/aya/latest/src/aya/maps/mod.rs.html#664-668)

The type returned in the event of a conversion error.

#### `fn try_from(map: &'a Map) -> Result<Self, Self::Error>`

[Source](https://docs.rs/aya/latest/src/aya/maps/mod.rs.html#664-668)

Performs the conversion.

## Auto Trait Implementations

### `impl<T, K, V> Freeze for HashMap<T, K, V> where T: Freeze, PhantomData<(K, V)>: Freeze,`

## Blanket Implementations

### `impl<T, U> Into<U> for T where U: From<T>,`

[Source](https://doc.rust-lang.org/nightly/src/core/convert/mod.rs.html#769-771)

#### `fn into(self) -> U`

[Source](https://doc.rust-lang.org/nightly/src/core/convert/mod.rs.html#779)

Calls `U::from(self)`.

That is, this conversion is whatever the implementation of [`From<T> for U`](https://doc.rust-lang.org/nightly/core/convert/trait.From.html) chooses to do.
