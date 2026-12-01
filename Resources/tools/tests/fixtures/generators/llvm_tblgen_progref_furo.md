# 1 TableGen Programmer’s Reference

### 1.3.2 Identifiers

TableGen has name- and identifier-like tokens, which are case-sensitive.

```
ualpha        ::=  "a"..."z" | "A"..."Z" | "_"
TokIdentifier ::=  ("0"..."9")* ualpha (ualpha | "0"..."9")*
TokVarName    ::=  "$" ualpha (ualpha |  "0"..."9")*
```

Note that, unlike most languages, TableGen allows [`TokIdentifier`](#grammar-token-TokIdentifier) to begin with an integer. In case of ambiguity, a token is interpreted as a numeric literal rather than an identifier.

TableGen has the following reserved keywords, which cannot be used as identifiers:

```
assert     bit           bits          class         code
dag        def           dump          else          false
foreach    defm          defset        defvar        field
if         in            include       int           let
list       multiclass    string        then          true
```

> [!WARNING]
> The `field` reserved word is deprecated, except when used with the CodeEmitterGen backend where it’s used to distinguish normal record fields from encoding fields.

### 1.6.2 `def` — define a concrete record

A `def` statement defines a new concrete record.

```
Def       ::=  "def" [NameValue] RecordBody
NameValue ::=  Value (parsed in a special mode)
```

The name value is optional. If specified, it is parsed in a special mode where undefined (unrecognized) identifiers are interpreted as literal strings. In particular, global identifiers are considered unrecognized. These include global variables defined by `defvar` and `defset`. A record name can be the null string.

If no name value is given, the record is *anonymous*. The final name of an anonymous record is unspecified but globally unique.

Special handling occurs if a `def` appears inside a `multiclass` statement. See the `multiclass` section below for details.

A record can inherit from one or more classes by specifying the [`ParentClassList`](#grammar-token-ParentClassList) clause at the beginning of its record body. All of the fields in the parent classes are added to the record. If two or more parent classes provide the same field, the record ends up with the field value of the last parent class.

As a special case, the name of a record can be passed as a template argument to that record’s parent classes. For example:

``` text
class A <dag d> {
  dag the_dag = d;
}

def rec1 : A<(ops rec1)>;
```

The DAG `(ops rec1)` is passed as a template argument to class `A`. Notice that the DAG includes `rec1`, the record being defined.

The steps taken to create a new record are somewhat complex. See [How records are built](#how-records-are-built).

See [Examples: classes and records](#examples-classes-and-records) for examples.

### 1.7.1 Directed acyclic graphs (DAGs)

A directed acyclic graph can be represented directly in TableGen using the `dag` datatype. A DAG node consists of an operator and zero or more arguments (or operands). Each argument can be of any desired type. By using another DAG node as an argument, an arbitrary graph of DAG nodes can be built.

The syntax of a `dag` instance is:

``` text
(operator argument1, argument2, ...)
```

The operator must be present and must be a record. There can be zero or more arguments, separated by commas. The operator and arguments can have three formats.

| Format           | Meaning                                        |
|------------------|------------------------------------------------|
| *value*          | argument value                                 |
| *value*`:`*name* | argument value and associated name             |
| *name*           | argument name with unset (uninitialized) value |

The *value* can be any TableGen value. The *name*, if present, must be a [`TokVarName`](#grammar-token-TokVarName), which starts with a dollar sign (`$`). The purpose of a name is to tag an operator or argument in a DAG with a particular meaning, or to associate an argument in one DAG with a like-named argument in another DAG.

The following bang operators are useful for working with DAGs: `!con`, `!dag`, `!empty`, `!foreach`, `!getdagarg`, `!getdagname`, `!getdagop`, `!getdagopname`, `!setdagarg`, `!setdagname`, `!setdagop`, `!setdagopname`, `!size`.

### 1.7.3 How records are built

The following steps are taken by TableGen when a record is built. Classes are simply abstract records and so go through the same steps.

1.  Build the record name ([`NameValue`](#grammar-token-NameValue)) and create an empty record.
2.  Parse the parent classes in the [`ParentClassList`](#grammar-token-ParentClassList) from left to right, visiting each parent class’s ancestor classes from top to bottom.

> 1.  Add the fields from the parent class to the record.
> 2.  Substitute the template arguments into those fields.
> 3.  Add the parent class to the record’s list of inherited classes.

3.  Apply any top-level `let` bindings to the record. Recall that top-level bindings only apply to inherited fields.
4.  Parse the body of the record.

> - Add any fields to the record.
> - Modify the values of fields according to local `let` statements.
> - Define any `defvar` variables.

5.  Make a pass over all the fields to resolve any inter-field references.
6.  Add the record to the final record list.

Because references between fields are resolved (step 5) after `let` bindings are applied (step 3), the `let` statement has unusual power. For example:

``` text
class C <int x> {
  int Y = x;
  int Yplus1 = !add(Y, 1);
  int xplus1 = !add(x, 1);
}

let Y = 10 in {
  def rec1 : C<5> {
  }
}

def rec2 : C<5> {
  let Y = 10;
}
```

In both cases, one where a top-level `let` is used to bind `Y` and one where a local `let` does the same thing, the results are:

``` text
def rec1 {      // C
  int Y = 10;
  int Yplus1 = 11;
  int xplus1 = 6;
}
def rec2 {      // C
  int Y = 10;
  int Yplus1 = 11;
  int xplus1 = 6;
}
```

`Yplus1` is 11 because the `let Y` is performed before the `!add(Y, 1)` is resolved. Use this power wisely.
