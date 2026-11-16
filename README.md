# Python 进阶 10 天深入学习手册

> 适用人群：已掌握 Python 基础，写过 PyQt 简单桌面应用、简单爬虫
> 建议节奏：每天 3~4 小时（理论 40% + 编码 60%）
> 推荐环境：Python 3.11+、VS Code / PyCharm、Git

---

## 目录

- [学习路线总览](#学习路线总览)
- [Day 1：数据模型与 Pythonic 写法](#day-1数据模型与-pythonic-写法)
- [Day 2：函数进阶——闭包、装饰器、函数式工具](#day-2函数进阶闭包装饰器函数式工具)
- [Day 3：迭代器、生成器、上下文管理器与异常](#day-3迭代器生成器上下文管理器与异常)
- [Day 4：面向对象深入与类型注解](#day-4面向对象深入与类型注解)
- [Day 5：工程化——环境、包、测试、日志](#day-5工程化环境包测试日志)
- [Day 6：并发（一）GIL、线程与进程](#day-6并发一gil线程与进程)
- [Day 7：并发（二）asyncio 与异步爬虫](#day-7并发二asyncio-与异步爬虫)
- [Day 8：数据库、Pydantic 与 FastAPI](#day-8数据库pydantic-与-fastapi)
- [Day 9：性能优化与 PyQt 进阶打包](#day-9性能优化与-pyqt-进阶打包)
- [Day 10：综合项目与复盘](#day-10综合项目与复盘)
- [附录：后续方向、资源、速查表](#附录)

---

## 学习路线总览

```
语言内功 ──► 工程化 ──► 并发与性能 ──► 方向深耕 ──► 综合实战
(Day1-4)    (Day5)     (Day6-7,9)     (Day8-9)     (Day10)
```

| 阶段 | 天数 | 核心目标 |
|---|---|---|
| 语言内功 | Day 1–4 | 理解 Python 对象模型，写出 Pythonic、可复用的代码 |
| 工程化 | Day 5 | 项目可维护、可测试、可交付 |
| 并发与性能 | Day 6–7、9 | 掌握线程/进程/协程，会定位并解决性能瓶颈 |
| 方向深耕 | Day 8–9 | Web 后端（FastAPI）+ 桌面（PyQt）进阶 |
| 综合实战 | Day 10 | 做出完整作品并沉淀成果 |

---

## Day 1：数据模型与 Pythonic 写法

### 学习目标
理解"一切皆对象"，掌握魔术方法，能让自定义类像内置类型一样自然使用。

### 1. 对象与内存模型
- 对象三要素：`id`（身份）、`type`（类型）、`value`（值）
- `is` 与 `==` 的区别（身份 vs 相等）
- 可变类型（list/dict/set）与不可变类型（int/str/tuple/frozenset）
- 小整数池、字符串驻留（了解即可，不要依赖）
- 赋值是"绑定名字"，不是拷贝；浅拷贝 `copy.copy` vs 深拷贝 `copy.deepcopy`
- 常见坑：`a = [[0]*3]*3`、函数默认参数为可变对象

```python
a = [[0] * 3] * 3
a[0][0] = 1
print(a)  # [[1,0,0],[1,0,0],[1,0,0]]  三行是同一个对象！

b = [[0] * 3 for _ in range(3)]  # 正确写法
```

### 2. 魔术方法（特殊方法）
| 类别 | 方法 | 作用 |
|---|---|---|
| 构造/表示 | `__new__` `__init__` `__repr__` `__str__` | 创建与打印（`repr` 面向开发者，`str` 面向用户） |
| 比较 | `__eq__` `__lt__` `__le__` ... | 定义比较；重写 `__eq__` 时应同时设计 `__hash__` |
| 容器 | `__len__` `__getitem__` `__setitem__` `__contains__` `__iter__` | 让类表现为序列/映射 |
| 运算 | `__add__` `__mul__` `__radd__` `__neg__` `__abs__` | 运算符重载 |
| 调用 | `__call__` | 让实例可像函数一样调用 |
| 布尔 | `__bool__` `__len__` | 决定真值判断 |

```python
from functools import total_ordering
import math

@total_ordering
class Vector2D:
    __slots__ = ("x", "y")

    def __init__(self, x: float, y: float):
        self.x, self.y = x, y

    def __repr__(self):
        return f"Vector2D({self.x!r}, {self.y!r})"

    def __eq__(self, other):
        if not isinstance(other, Vector2D):
            return NotImplemented
        return (self.x, self.y) == (other.x, other.y)

    def __lt__(self, other):
        return abs(self) < abs(other)

    def __hash__(self):
        return hash((self.x, self.y))

    def __add__(self, other):
        return Vector2D(self.x + other.x, self.y + other.y)

    def __mul__(self, k):
        return Vector2D(self.x * k, self.y * k)

    __rmul__ = __mul__

    def __abs__(self):
        return math.hypot(self.x, self.y)

    def __bool__(self):
        return bool(abs(self))
```

### 3. 推导式、解包与新语法
- 列表/字典/集合推导式、生成器表达式
- 解包：`a, *rest = seq`、`{**d1, **d2}`、`print(*items)`
- 海象运算符：`if (n := len(data)) > 10:`
- `match-case` 结构化模式匹配（3.10+）
- f-string 高级用法：`f"{x:>10.2f}"`、`f"{x=}"`

### 4. dataclasses 与 enum
- `@dataclass(frozen=True, slots=True, order=True)`
- `field(default_factory=list)`、`__post_init__`、`asdict` / `astuple`
- `Enum`、`IntEnum`、`StrEnum`（3.11+）、`auto()`、`Flag`

```python
from dataclasses import dataclass, field
from enum import Enum, auto

class Status(Enum):
    PENDING = auto()
    DONE = auto()

@dataclass(slots=True)
class Task:
    title: str
    status: Status = Status.PENDING
    tags: list[str] = field(default_factory=list)
```

### 5. collections 标准库
| 类型 | 用途 |
|---|---|
| `defaultdict` | 分组、计数、聚合 |
| `Counter` | 频次统计、`most_common` |
| `deque` | 两端 O(1) 队列、滑动窗口（`maxlen`） |
| `namedtuple` | 轻量不可变记录 |
| `ChainMap` | 多层配置覆盖 |
| `OrderedDict` | 需要 `move_to_end` 的场景（如 LRU） |

### 练习
1. 实现 `Vector2D`（见上），补充 `__sub__`、`__neg__`、`__iter__`（支持解包）
2. 用 `deque` 实现固定长度滑动平均
3. 用 `Counter` 统计一篇英文文章的词频 Top 10
4. 把以前写的某个"字典当对象"的代码改为 `dataclass`

### 自测题
- `__repr__` 与 `__str__` 同时存在时，`print()` 和交互式命令行分别调用谁？
- 为什么重写了 `__eq__` 后类默认变得不可哈希？
- `[]` 作为默认参数为什么危险？

### 当日产出
`vector.py` + 一份魔术方法速查笔记

---

## Day 2：函数进阶——闭包、装饰器、函数式工具

### 学习目标
彻底理解函数是一等对象，能熟练编写各类装饰器，并善用 `functools` / `itertools`。

### 1. 函数基础深入
- 参数种类：位置、默认、`*args`、仅限关键字、`**kwargs`
- 参数分隔符：`def f(a, b, /, c, *, d)`（`/` 前仅位置，`*` 后仅关键字）
- 函数属性：`__name__` `__doc__` `__defaults__` `__annotations__`
- 一等公民：函数可赋值、传参、返回、存入容器

### 2. 作用域与闭包
- LEGB 规则：Local → Enclosing → Global → Built-in
- `global` 与 `nonlocal`
- 闭包：内部函数捕获外部变量（`__closure__`）
- **延迟绑定陷阱**：

```python
funcs = [lambda: i for i in range(3)]
print([f() for f in funcs])  # [2, 2, 2]

funcs = [lambda i=i: i for i in range(3)]  # 正确：默认参数固化
print([f() for f in funcs])  # [0, 1, 2]
```

### 3. 装饰器（重点）
- 本质：`func = decorator(func)`
- 必须使用 `functools.wraps` 保留元信息
- 三种形态：无参装饰器、带参装饰器（三层嵌套）、类装饰器
- 多个装饰器叠加的执行顺序（自下而上装饰，自上而下执行）
- 用类实现装饰器（`__call__`）

```python
import functools, time

def retry(times=3, delay=1.0, exceptions=(Exception,)):
    def decorator(func):
        @functools.wraps(func)
        def wrapper(*args, **kwargs):
            last = None
            for i in range(1, times + 1):
                try:
                    return func(*args, **kwargs)
                except exceptions as e:
                    last = e
                    print(f"[retry] {func.__name__} 第{i}次失败: {e}")
                    time.sleep(delay)
            raise last
        return wrapper
    return decorator

@retry(times=3, delay=0.5)
def fetch(url): ...
```

### 4. functools 工具箱
| 工具 | 说明 |
|---|---|
| `lru_cache` / `cache` | 记忆化缓存（参数须可哈希） |
| `partial` | 固定部分参数生成新函数 |
| `singledispatch` | 基于首参数类型的函数重载 |
| `reduce` | 归约 |
| `cached_property` | 惰性计算并缓存的属性 |
| `wraps` | 保留被装饰函数元信息 |

### 5. itertools 工具箱
- 无限迭代器：`count` `cycle` `repeat`
- 组合迭代器：`product` `permutations` `combinations`
- 过滤/分组：`islice` `takewhile` `dropwhile` `groupby`（需先排序）
- 其他：`chain` `chain.from_iterable` `accumulate` `zip_longest` `pairwise`（3.10+）`batched`（3.12+）

### 练习
1. 实现 `@timer`（打印耗时）、`@retry`、`@cache_with_ttl(seconds)` 三个装饰器
2. 实现 `@validate_types`：根据类型注解检查参数类型
3. 用 `singledispatch` 实现 `to_json(obj)` 支持 `int/str/list/dict/datetime`
4. 用 `itertools.groupby` 对日志按日期分组统计

### 自测题
- 不加 `wraps` 会有什么后果？
- `lru_cache` 在方法上使用有什么内存泄漏风险？
- 带参装饰器为什么需要三层函数？

### 当日产出
`decorators.py`（附单元测试雏形）

---

## Day 3：迭代器、生成器、上下文管理器与异常

### 学习目标
掌握惰性计算与资源管理，写出内存友好、资源安全的代码。

### 1. 迭代协议
- 可迭代对象（`__iter__`）vs 迭代器（`__iter__` + `__next__`）
- `for` 循环的底层展开（`iter()` → 反复 `next()` → `StopIteration`）
- 迭代器只能消费一次；可迭代对象可重复迭代
- 内置函数：`iter(callable, sentinel)`、`enumerate`、`zip`、`reversed`

```python
class Countdown:
    def __init__(self, n): self.n = n
    def __iter__(self):
        n = self.n
        while n > 0:
            yield n
            n -= 1
```

### 2. 生成器
- `yield` 暂停并返回值；函数调用返回生成器对象
- 生成器表达式：`(x*x for x in range(10**8))` 几乎不占内存
- `yield from`：委托子生成器、构建管道
- 生成器高级方法：`send()` / `throw()` / `close()`（协程的前身）
- 典型应用：大文件读取、数据流水线、无限序列

```python
def read_chunks(path, size=1024 * 1024):
    with open(path, "rb") as f:
        while chunk := f.read(size):
            yield chunk

def pipeline(lines):
    lines = (l.strip() for l in lines)
    lines = (l for l in lines if l and not l.startswith("#"))
    return (l.upper() for l in lines)
```

### 3. 上下文管理器
- `with` 的执行流程：`__enter__` → 代码块 → `__exit__(exc_type, exc, tb)`
- `__exit__` 返回 `True` 表示吞掉异常（慎用）
- `contextlib.contextmanager`：用生成器写上下文
- `contextlib.suppress` / `closing` / `redirect_stdout` / `ExitStack` / `nullcontext`
- 异步版本：`__aenter__` / `__aexit__`、`asynccontextmanager`

```python
from contextlib import contextmanager
import time, os

@contextmanager
def timer(name="block"):
    t = time.perf_counter()
    try:
        yield
    finally:
        print(f"{name}: {time.perf_counter() - t:.4f}s")

@contextmanager
def chdir(path):
    old = os.getcwd()
    os.chdir(path)
    try:
        yield
    finally:
        os.chdir(old)
```

### 4. 异常体系
- 异常层级：`BaseException` → `Exception` → 具体异常
- `try / except / else / finally` 各自语义
- 抛出：`raise`、`raise ... from e`（异常链）、`raise ... from None`
- 自定义异常：建立项目级异常基类
- `ExceptionGroup` 与 `except*`（3.11+，配合 asyncio.TaskGroup）
- EAFP（先做后道歉）vs LBYL（先检查再做）
- `traceback` 模块、`warnings` 模块

```python
class AppError(Exception):
    """项目异常基类"""

class NetworkError(AppError):
    def __init__(self, url, status=None):
        super().__init__(f"请求失败: {url} (status={status})")
        self.url, self.status = url, status
```

### 练习
1. 写 `chunked(iterable, n)` 生成器（每次产出 n 个元素的列表）
2. 对比"读入 1000 万个数的列表"与"生成器求和"的内存占用（`tracemalloc`）
3. 实现 `DBConnection` 上下文管理器：自动提交/回滚/关闭
4. 用 `ExitStack` 同时打开 N 个文件做合并

### 自测题
- `yield` 与 `return` 在生成器里同时存在会怎样？
- `with` 块内抛异常，`__exit__` 如何收到信息？
- `finally` 中 `return` 会带来什么问题？

### 当日产出
`iter_ctx.py` + 内存对比结果

---

## Day 4：面向对象深入与类型注解

### 学习目标
理解 Python 对象系统底层机制（MRO、描述符、元类入门），并用类型注解提升代码质量。

### 1. 继承与 MRO
- C3 线性化，查看 `Class.__mro__`
- `super()` 的真实含义：沿 MRO 找"下一个"，而非"父类"
- 多继承菱形问题、Mixin 设计规范（无状态、单一职责、命名 `XxxMixin`）
- 组合优于继承

### 2. 属性与方法类型
| 装饰器 | 作用 |
|---|---|
| `@property` / `.setter` | 受控属性访问 |
| `@classmethod` | 第一个参数是类，常用作替代构造器 |
| `@staticmethod` | 与类逻辑相关的普通函数 |
| `__slots__` | 限制属性、节省内存 |

### 3. 描述符协议（理解 Python 的"魔法"根源）
- `__get__` / `__set__` / `__delete__` / `__set_name__`
- 数据描述符 vs 非数据描述符、属性查找优先级
- `property`、`classmethod`、方法绑定，本质都是描述符

```python
class Typed:
    def __init__(self, typ, min_=None, max_=None):
        self.typ, self.min, self.max = typ, min_, max_

    def __set_name__(self, owner, name):
        self.name = "_" + name

    def __get__(self, obj, cls):
        return self if obj is None else getattr(obj, self.name)

    def __set__(self, obj, value):
        if not isinstance(value, self.typ):
            raise TypeError(f"需要 {self.typ.__name__}")
        if self.min is not None and value < self.min:
            raise ValueError(f"不能小于 {self.min}")
        if self.max is not None and value > self.max:
            raise ValueError(f"不能大于 {self.max}")
        setattr(obj, self.name, value)

class User:
    age = Typed(int, 0, 150)
    def __init__(self, age): self.age = age
```

### 4. 抽象与协议
- `abc.ABC` + `@abstractmethod`：强制子类实现
- 鸭子类型 vs 名义类型 vs `typing.Protocol`（结构化子类型）
- `isinstance` / `issubclass` 与 `__subclasshook__`

### 5. 元类入门
- `type(name, bases, dict)` 动态创建类
- 类也是对象，`type` 是默认元类
- `__new__` vs `__init__`
- `__init_subclass__`（多数场景可替代元类，更简单）
- 典型用途：插件注册、ORM 字段收集、单例（了解原理，不滥用）

```python
class Plugin:
    registry: dict[str, type] = {}
    def __init_subclass__(cls, **kw):
        super().__init_subclass__(**kw)
        Plugin.registry[cls.__name__] = cls
```

### 6. 类型注解
- 基础：`int | None`、`list[str]`、`dict[str, int]`、`tuple[int, ...]`
- 进阶：`Callable`、`TypeVar`、`Generic`、`ParamSpec`、`Literal`、`Final`、`Self`
- `TypedDict`、`NamedTuple`、`Annotated`
- `from __future__ import annotations`、`TYPE_CHECKING`（避免循环导入）
- 静态检查：`mypy --strict` 或 `pyright`
- 注解在运行时默认不强制，只是元数据

### 练习
1. 用描述符实现 `Field` 系统，做一个 50 行的迷你 ORM（自动生成 `CREATE TABLE` 语句）
2. 用 `__init_subclass__` 实现命令/插件自动注册
3. 给 Day 1~3 代码补全类型注解，通过 `mypy --strict`
4. 用 `Protocol` 定义 `Renderer` 接口，让两个无继承关系的类都满足

### 自测题
- `super().__init__()` 在多继承中调用的到底是谁？
- 为什么 `property` 不能直接用于类级别属性？
- `Protocol` 与 `ABC` 各适合什么场景？

### 当日产出
`mini_orm.py`、mypy 零报错的类型化代码

---

## Day 5：工程化——环境、包、测试、日志

### 学习目标
把"能跑的脚本"升级为"可维护、可测试、可发布的项目"。

### 1. 环境与依赖管理
- `venv` 基本流程：创建 → 激活 → `pip install` → `pip freeze`
- 现代工具：`uv`（极快）、`poetry`、`pdm`
- `pyproject.toml` 作为项目唯一配置入口（元数据、依赖、工具配置）
- 依赖锁定与可复现构建
- `pip install -e .` 可编辑安装

### 2. 项目结构（src 布局）
```
myproject/
├── pyproject.toml
├── README.md
├── src/
│   └── myproject/
│       ├── __init__.py
│       ├── core.py
│       └── utils/
│           └── __init__.py
├── tests/
│   ├── conftest.py
│   └── test_core.py
└── .gitignore
```

### 3. 模块与包机制
- `import` 搜索流程：`sys.modules` → `sys.path`
- 绝对导入 vs 相对导入、`__init__.py` 的作用、`__all__`
- 循环导入：重构分层、延迟导入、`TYPE_CHECKING`
- `if __name__ == "__main__":` 与 `python -m package`
- `__main__.py` 与命令行入口（`[project.scripts]`）
- 命令行参数：`argparse`（或 `typer` / `click`）

### 4. 测试（pytest）
- 断言重写：直接 `assert`
- fixture：`scope`、`yield` 做 setup/teardown、`conftest.py` 共享
- 参数化：`@pytest.mark.parametrize`
- 异常断言：`pytest.raises`
- mock：`unittest.mock.patch`、`MagicMock`、`monkeypatch`
- 临时文件：`tmp_path`；覆盖率：`pytest --cov`
- 测试原则：快速、独立、可重复；AAA（Arrange-Act-Assert）

```python
import pytest
from myproject.decorators import retry

def test_retry_success_after_failures():
    calls = {"n": 0}

    @retry(times=3, delay=0)
    def flaky():
        calls["n"] += 1
        if calls["n"] < 3:
            raise ValueError
        return "ok"

    assert flaky() == "ok"
    assert calls["n"] == 3

@pytest.mark.parametrize("a,b,expected", [(1, 2, 3), (0, 0, 0), (-1, 1, 0)])
def test_add(a, b, expected):
    assert a + b == expected
```

### 5. 日志（logging）
- 四大组件：Logger / Handler / Formatter / Filter
- 级别：DEBUG < INFO < WARNING < ERROR < CRITICAL
- 每个模块 `logger = logging.getLogger(__name__)`
- `RotatingFileHandler` / `TimedRotatingFileHandler`
- `logger.exception()` 自动记录堆栈；不要用 `print` 代替日志
- `dictConfig` 集中配置；了解 `loguru`

### 6. 代码质量工具链
- `ruff`：lint + format（可替代 flake8/isort/black）
- `mypy` / `pyright`：类型检查
- `pre-commit`：提交前自动检查
- Git：分支、提交规范（Conventional Commits）、`.gitignore`

### 7. 调试
- `breakpoint()` / `pdb` 常用命令：`n s c l p bt q`
- IDE 条件断点、`traceback.print_exc()`

### 练习
1. 将 Day 2 的 `decorators.py` 打包成 src 布局的包，写 ≥10 个 pytest 用例，覆盖率 ≥ 85%
2. 给旧爬虫项目接入 `logging`：控制台 INFO + 文件 DEBUG 轮转
3. 配置 `ruff` + `mypy` + `pre-commit`，让 `git commit` 自动检查
4. 用 `typer` 给工具加命令行界面

### 自测题
- `pip install -e .` 解决了什么问题？
- fixture 的 `scope="session"` 和 `"function"` 有何区别？
- 为什么库代码里不应该调用 `logging.basicConfig`？

### 当日产出
一个结构规范、带测试与日志的小型 Python 包，已推送 GitHub

---

## Day 6：并发（一）GIL、线程与进程

### 学习目标
理解 Python 并发模型，能根据任务类型选择正确的并发方案。

### 1. 核心概念
| 概念 | 说明 |
|---|---|
| 并发 (Concurrency) | 多任务交替推进（逻辑上同时） |
| 并行 (Parallelism) | 多任务真正同时执行（多核） |
| IO 密集 | 大部分时间在等网络/磁盘 → 线程/协程 |
| CPU 密集 | 大部分时间在计算 → 多进程/C 扩展 |

### 2. GIL（全局解释器锁）
- CPython 中同一时刻只有一个线程执行 Python 字节码
- 对 IO 密集影响小（IO 等待时释放 GIL）；对 CPU 密集多线程无加速
- `sys.setswitchinterval`、GIL 释放场景（IO、部分 C 扩展如 numpy）
- 3.13 起实验性 free-threading（无 GIL 构建），了解现状即可

### 3. threading
- `Thread`：`start` / `join` / `daemon`
- 同步原语：`Lock` `RLock` `Event` `Condition` `Semaphore` `Barrier`
- `queue.Queue`：线程安全队列，生产者-消费者首选
- `threading.local`：线程局部数据
- 线程安全：`counter += 1` 非原子，需加锁
- 死锁的四个条件与规避（固定加锁顺序、超时、减少锁粒度）

```python
import threading

lock = threading.Lock()
counter = 0

def work():
    global counter
    for _ in range(100_000):
        with lock:
            counter += 1
```

### 4. multiprocessing
- `Process`、`Pool`、`Queue`、`Pipe`
- 共享数据：`Value` / `Array` / `Manager` / `shared_memory`
- 启动方式：`fork` / `spawn` / `forkserver`（Windows/macOS 默认 spawn，**必须有 `if __name__ == "__main__":`**）
- 进程间通信需要序列化（pickle），开销不可忽略

### 5. concurrent.futures（推荐的高层接口）
```python
from concurrent.futures import ThreadPoolExecutor, ProcessPoolExecutor, as_completed

with ThreadPoolExecutor(max_workers=16) as ex:
    futures = {ex.submit(fetch, url): url for url in urls}
    for fut in as_completed(futures):
        try:
            print(futures[fut], fut.result())
        except Exception as e:
            print("失败", futures[fut], e)
```
- `submit` / `map` / `as_completed` / `wait`
- `Future`：`result(timeout)` / `exception` / `cancel` / `add_done_callback`

### 6. 常见并发模式
- 生产者-消费者
- 工作池（Worker Pool）
- 扇出/扇入（Fan-out / Fan-in）
- 优雅退出：哨兵值（sentinel）、`Event`

### 练习
1. 把爬虫改造成线程池版，对比单线程耗时
2. 演示竞态：不加锁的计数器 vs 加锁计数器
3. 用 `ProcessPoolExecutor` 做 CPU 密集任务（素数统计 / 图片批处理），对比线程池
4. 用 `Queue` 实现"下载线程 + 解析线程 + 存储线程"流水线

### 性能对比模板

| 方案 | 100 个请求耗时 | CPU 密集任务耗时 | 结论 |
|---|---|---|---|
| 单线程 | | | |
| 多线程 | | | |
| 多进程 | | | |

### 自测题
- 为什么多线程爬虫能提速，多线程做数学计算却不能？
- Windows 下用多进程为什么必须写 `__main__` 保护？
- 线程池 `max_workers` 如何确定？

### 当日产出
`threaded_crawler.py`、`cpu_bench.py` 与填好的性能对比表

---

## Day 7：并发（二）asyncio 与异步爬虫

### 学习目标
掌握事件循环与协程，能写出高并发、可限流、可取消的异步程序。

### 1. 核心模型
- 单线程 + 事件循环 + 协作式调度：遇到 `await` 才让出控制权
- 协程函数 `async def` 调用后返回协程对象，不会自动运行
- 三个可等待对象：协程、`Task`、`Future`
- 入口：`asyncio.run(main())`

```python
import asyncio

async def main():
    await asyncio.sleep(1)
    return "done"

print(asyncio.run(main()))
```

### 2. 并发组织
| API | 用途 |
|---|---|
| `asyncio.create_task` | 立即调度协程并发运行 |
| `asyncio.gather` | 并发等待多个，按顺序返回结果；`return_exceptions=True` |
| `asyncio.TaskGroup`（3.11+） | 结构化并发，一个失败其余自动取消 |
| `asyncio.wait` / `as_completed` | 灵活的完成通知 |
| `asyncio.timeout` / `wait_for` | 超时控制 |
| `Task.cancel()` | 取消，协程内捕获 `CancelledError`（清理后应重新抛出） |

### 3. 同步原语与限流
- `asyncio.Semaphore`：控制并发数（爬虫必备）
- `asyncio.Lock` / `Event` / `Queue`
- 令牌桶/漏桶限速（每秒 N 个请求）

```python
import asyncio, httpx

sem = asyncio.Semaphore(50)

async def fetch(client, url):
    async with sem:
        for attempt in range(3):
            try:
                r = await client.get(url, timeout=10)
                r.raise_for_status()
                return r.text
            except httpx.HTTPError:
                await asyncio.sleep(2 ** attempt)   # 指数退避
        return None

async def main(urls):
    async with httpx.AsyncClient(http2=False) as client:
        return await asyncio.gather(*(fetch(client, u) for u in urls))
```

### 4. 异步生态
- HTTP：`httpx.AsyncClient`、`aiohttp`
- 文件：`aiofiles`
- 数据库：`aiosqlite`、`asyncpg`、SQLAlchemy async
- 异步迭代器 `__aiter__`/`__anext__`、异步生成器 `async for`、`async with`

### 5. 与同步代码混用
- 阻塞函数放线程：`await asyncio.to_thread(func, ...)` / `loop.run_in_executor`
- CPU 密集放进程池：`loop.run_in_executor(ProcessPoolExecutor(), ...)`
- **最大的坑**：在协程里调用 `time.sleep` / `requests.get` 会卡死整个事件循环

### 6. 异步爬虫工程要点
- 复用 `ClientSession` / `AsyncClient`（连接池）
- 并发数、超时、重试、指数退避、随机延时
- 请求头（User-Agent）、Cookie、代理（了解）
- 去重（URL 集合/布隆过滤器）、断点续爬、结果批量入库
- 遵守 robots.txt 与网站使用条款，控制访问频率

### 练习
1. 写异步爬虫：并发 50、失败重试、限速、结果写入 SQLite
2. 用 `asyncio.Queue` 实现生产者（URL 发现）/ 消费者（抓取）模型
3. 用 `TaskGroup` + `timeout` 实现"整批任务最多 30 秒"
4. 与 Day 6 线程版对比速度与资源占用

### 自测题
- `await` 一个 Task 与直接 `await` 协程有何区别？
- `gather` 中一个任务异常，其他任务会怎样？
- 为什么 `asyncio` 不适合 CPU 密集任务？

### 当日产出
`async_crawler.py`（含重试、限流、入库）

---

## Day 8：数据库、Pydantic 与 FastAPI

### 学习目标
掌握数据持久化与 Web API 开发，把爬虫数据变成服务。

### 1. SQL 与 SQLite 回顾
- DDL/DML：建表、增删改查、`JOIN`、`GROUP BY`、子查询
- 索引：原理（B+ 树）、何时建索引、`EXPLAIN QUERY PLAN`
- 事务与 ACID、`WAL` 模式
- 参数化查询（**永远不要拼接 SQL，防注入**）

### 2. SQLAlchemy 2.0
- Core vs ORM、`Engine` / `Session`
- 声明式模型：`DeclarativeBase`、`Mapped[...]`、`mapped_column`
- 关系：`relationship`、一对多/多对多
- 查询：`select()`、`where`、`order_by`、`limit/offset`
- 加载策略（N+1 问题）：`selectinload` / `joinedload`
- 迁移：`Alembic`

```python
from sqlalchemy import String, create_engine, select
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, Session

class Base(DeclarativeBase): ...

class Article(Base):
    __tablename__ = "articles"
    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(200), index=True)
    url: Mapped[str] = mapped_column(unique=True)

engine = create_engine("sqlite:///data.db")
Base.metadata.create_all(engine)

with Session(engine) as s:
    s.add(Article(title="Hello", url="https://x.com/1"))
    s.commit()
    rows = s.scalars(select(Article).where(Article.title.like("%He%"))).all()
```

### 3. Pydantic v2
- `BaseModel`、字段类型、`Field(...)` 约束（`gt` `max_length` `pattern`）
- 校验器：`field_validator`、`model_validator`
- 序列化：`model_dump()` / `model_validate()` / `model_dump_json()`
- `pydantic-settings`：从环境变量/.env 读取配置

### 4. FastAPI
- 路由与方法：`@app.get/post/put/delete`
- 路径参数、查询参数、请求体、`Response` 模型（`response_model`）
- 依赖注入 `Depends`（数据库会话、鉴权、分页参数）
- 状态码与异常：`HTTPException`、自定义异常处理器
- 后台任务 `BackgroundTasks`、中间件、CORS
- 自动文档：`/docs`（Swagger）、`/redoc`
- 运行：`uvicorn main:app --reload`
- `async def` 与 `def` 路由的区别（`def` 路由跑在线程池）

```python
from fastapi import FastAPI, Depends, HTTPException, Query
from pydantic import BaseModel

app = FastAPI(title="Crawler API")

class ArticleOut(BaseModel):
    id: int
    title: str
    url: str
    model_config = {"from_attributes": True}

def get_db():
    with Session(engine) as s:
        yield s

@app.get("/articles", response_model=list[ArticleOut])
def list_articles(
    q: str | None = None,
    page: int = Query(1, ge=1),
    size: int = Query(20, le=100),
    db: Session = Depends(get_db),
):
    stmt = select(Article)
    if q:
        stmt = stmt.where(Article.title.contains(q))
    return db.scalars(stmt.offset((page - 1) * size).limit(size)).all()

@app.get("/articles/{aid}", response_model=ArticleOut)
def get_article(aid: int, db: Session = Depends(get_db)):
    obj = db.get(Article, aid)
    if not obj:
        raise HTTPException(404, "文章不存在")
    return obj
```

### 5. HTTP 与 API 设计
- RESTful 约定、常用状态码（200/201/204/400/401/403/404/422/500）
- 认证：API Key、JWT（原理：签名 + 过期时间）、OAuth2（了解）
- 分页、过滤、排序的统一约定；统一错误响应格式
- 测试：`TestClient` + pytest

### 练习
1. 为 Day 7 爬虫数据设计表结构，用 SQLAlchemy 入库
2. 实现 CRUD + 分页 + 关键词搜索 + 按时间过滤
3. 增加简单的 API Key 鉴权
4. 用 `TestClient` 写 5 个接口测试

### 自测题
- 为什么 FastAPI 的 `def` 路由不会阻塞其他请求？
- N+1 查询问题是什么？怎么解决？
- Pydantic 模型与 ORM 模型为什么要分开？

### 当日产出
可运行的 FastAPI 服务（访问 `/docs` 可交互测试）

---

## Day 9：性能优化与 PyQt 进阶打包

### 学习目标
掌握"先测量、后优化"的方法；让桌面应用流畅不卡顿并能打包发布。

### 上半：性能优化

#### 1. 测量工具
| 工具 | 用途 |
|---|---|
| `time.perf_counter` / `timeit` | 微基准测试 |
| `cProfile` + `snakeviz` | 函数级耗时分析 |
| `line_profiler` | 逐行耗时 |
| `tracemalloc` / `memory_profiler` | 内存分析 |
| `py-spy` | 无侵入采样分析运行中的进程 |

```bash
python -m cProfile -o out.prof main.py
snakeviz out.prof
```

#### 2. 优化策略（由高到低收益）
1. **算法与数据结构**：O(n²) → O(n log n)；用 `set`/`dict` 做查找
2. 减少重复计算：缓存、预计算、提前退出
3. 使用内置函数与标准库（C 实现）：`sum` `sorted` `str.join`
4. 减少属性/全局查找：局部变量化、`__slots__`
5. 批量与向量化：`numpy`
6. IO 优化：批量读写、缓冲、并发
7. 即时编译/扩展：`numba`、Cython、Rust 扩展（了解）

```python
# 字符串拼接
s = "".join(parts)          # 好
# s += x 循环               # 差

# 成员判断
seen = set(items)           # O(1)
```

### 下半：PyQt 进阶

#### 3. 信号与槽进阶
- 自定义信号 `pyqtSignal(type)`、`pyqtSlot`
- 信号连接方式、断开、`lambda` 与 `functools.partial` 传参
- 跨线程信号默认排队（QueuedConnection）→ 线程安全地更新 UI

#### 4. 多线程防卡死（核心）
- **规则：只在主线程操作控件**
- 方案对比

| 方案 | 适用 |
|---|---|
| `QThread` + Worker 对象（`moveToThread`） | 长期运行/可控生命周期的任务 |
| `QThreadPool` + `QRunnable` | 大量短任务 |
| `asyncio` 集成（`qasync`） | 想用异步库时 |

```python
from PyQt6.QtCore import QObject, QThread, pyqtSignal

class Worker(QObject):
    progress = pyqtSignal(int)
    finished = pyqtSignal()
    result = pyqtSignal(object)

    def __init__(self):
        super().__init__()
        self._cancel = False

    def cancel(self): self._cancel = True

    def run(self):
        for i in range(100):
            if self._cancel:
                break
            do_work(i)
            self.progress.emit(i + 1)
        self.finished.emit()

# 主窗口中
self.thread = QThread()
self.worker = Worker()
self.worker.moveToThread(self.thread)
self.thread.started.connect(self.worker.run)
self.worker.progress.connect(self.progress_bar.setValue)
self.worker.finished.connect(self.thread.quit)
self.thread.start()
```

#### 5. Model/View 架构
- `QAbstractTableModel`：实现 `rowCount` / `columnCount` / `data` / `headerData`
- `QSortFilterProxyModel`：排序与过滤
- `QStyledItemDelegate`：自定义单元格渲染/编辑
- 大数据量用 Model/View 而非 `QTableWidget`

#### 6. 界面与工程化
- QSS 样式表、主题切换、资源文件（`.qrc` → `pyrcc`/直接用文件路径）
- 多窗口管理、对话框、托盘图标、拖拽、快捷键
- Qt Designer（`.ui`）与代码界面的取舍
- 架构：界面（View）— 控制（Presenter/Controller）— 业务/数据（Model），业务逻辑不依赖 Qt 便于测试
- 配置保存：`QSettings`；日志接入

#### 7. 打包发布
- `PyInstaller`：`pyinstaller -F -w --name MyApp --icon app.ico main.py`
- `.spec` 文件配置：`datas`（资源）、`hiddenimports`、`excludes`
- 资源路径：用 `sys._MEIPASS` 或 `importlib.resources` 处理
- 常见问题：缺少插件/DLL、体积过大（虚拟环境精简）、杀软误报
- 备选：`Nuitka`（编译，性能与体积更优）、安装包制作（Inno Setup / NSIS）

```python
import sys, os
def resource_path(rel):
    base = getattr(sys, "_MEIPASS", os.path.abspath("."))
    return os.path.join(base, rel)
```

### 练习
1. 对一个慢函数做 profile，定位瓶颈，优化 ≥ 2 倍并记录前后数据
2. 在 PyQt 应用中加入后台任务：进度条 + 取消按钮 + 完成通知
3. 用 `QAbstractTableModel` 显示 10 万行数据，支持搜索与排序
4. 用 PyInstaller 打包并在**未装 Python 的机器**上测试

### 自测题
- 为什么子线程里直接 `label.setText()` 会出问题？
- `QThread` 子类化 `run` 与 `moveToThread` 两种方式的区别？
- `--onefile` 启动慢的原因？

### 当日产出
流畅不卡顿的 GUI + 可执行文件 + 一份优化前后对比报告

---

## Day 10：综合项目与复盘

### 项目：数据采集与管理平台

```
┌────────────┐   写入   ┌───────────┐   REST   ┌──────────────┐
│ 异步爬虫    │ ───────► │ SQLite/DB │ ◄─────── │ FastAPI 服务  │
│ (Day 7)    │          │ (Day 8)   │          │ (Day 8)      │
└────────────┘          └───────────┘          └──────┬───────┘
                                                       │ HTTP
                                              ┌────────▼────────┐
                                              │ PyQt 桌面客户端  │
                                              │ 展示/搜索/导出   │
                                              │ (Day 9)         │
                                              └─────────────────┘
```

### 功能清单
**必做**
- [ ] 异步爬虫：并发/限流/重试/去重/入库
- [ ] FastAPI：列表、详情、搜索、分页、统计接口
- [ ] PyQt 客户端：表格展示、关键词搜索、后台刷新（不卡界面）、导出 CSV
- [ ] 日志系统与统一配置（`.env`）
- [ ] 核心逻辑单元测试（pytest）

**选做**
- [ ] 定时任务（APScheduler）自动增量采集
- [ ] Docker 化 API 服务（Dockerfile + docker-compose）
- [ ] 数据可视化（matplotlib / pyqtgraph）
- [ ] GitHub Actions：自动测试 + lint
- [ ] PyInstaller 打包客户端

### 推荐目录
```
data-platform/
├── pyproject.toml
├── README.md
├── .env.example
├── src/platform/
│   ├── crawler/      # 异步爬虫
│   ├── db/           # 模型与会话
│   ├── api/          # FastAPI
│   ├── gui/          # PyQt 客户端
│   ├── core/         # 配置、日志、异常
│   └── __main__.py
├── tests/
└── scripts/
```

### 验收清单
- [ ] 结构规范，依赖由 `pyproject.toml` 管理
- [ ] 关键模块有类型注解，`mypy` 通过
- [ ] 测试覆盖核心逻辑，`pytest` 全绿
- [ ] 日志完整、异常处理合理、无裸 `except:`
- [ ] README 含：简介、截图、安装、运行、架构图
- [ ] 代码已推送 GitHub，提交信息清晰

### 复盘模板
```markdown
## 10 天复盘
- 掌握最扎实的 3 个知识点：
- 仍然模糊的 3 个知识点：
- 项目中遇到的最大坑及解决方法：
- 下一阶段（30 天）目标：
```

---

## 附录

### A. 10 天之后：方向选择

| 方向 | 学习内容 | 项目建议 |
|---|---|---|
| 桌面应用 | PyQt/PySide 深入、自定义控件、插件架构、自动更新 | 本地笔记/下载管理器 |
| 爬虫/自动化 | Playwright、反爬与代理池、Scrapy、分布式（Redis）、任务调度 | 价格监控系统 |
| Web 后端 | Django / FastAPI 深入、Redis、消息队列、Docker、Nginx、部署 | 博客/电商后端 |
| 数据分析 / AI | numpy、pandas、matplotlib、scikit-learn、PyTorch | 数据看板/预测模型 |
| 运维/脚本 | `subprocess`、`paramiko`、Ansible、CI/CD | 自动化巡检工具 |

### B. 推荐资源
- **书籍**：《流畅的 Python（第 2 版）》（主线）、《Effective Python》、《Python Cookbook》、《Python 并发编程》
- **文档**：docs.python.org（Data Model、asyncio、typing）、FastAPI 官方文档、SQLAlchemy 2.0 教程、Qt for Python 文档
- **规范**：PEP 8、PEP 20（Python 之禅）、PEP 484（类型注解）、PEP 3156（asyncio）
- **阅读源码**：`functools`、`collections`、`requests`、`httpx`、`fastapi`
- **练习**：Exercism Python、LeetCode、Advent of Code

### C. 每日学习节奏建议
| 时段 | 内容 |
|---|---|
| 30 分钟 | 复习前一天要点 |
| 60 分钟 | 学习当天知识点（官方文档 + 书） |
| 90 分钟 | 动手写 demo 与练习 |
| 30 分钟 | 整理笔记/博客，提交 Git |

### D. 常见陷阱速查
- 可变默认参数、`[[0]*n]*m`
- 闭包延迟绑定
- 在 `for` 中修改正在遍历的列表
- 协程里调用阻塞函数
- 多进程缺少 `__main__` 保护
- 子线程直接操作 Qt 控件
- 拼接 SQL 导致注入
- 裸 `except:` 吞掉异常
- 在库里调用 `logging.basicConfig`
- 过早优化：没有 profile 就不要优化

### E. 学习原则
1. **动手优先**：每个知识点至少一个可运行 demo。
2. **理解原理**：GIL、事件循环、描述符、MRO，懂了就不再神秘。
3. **旧项目新做**：用新知识重构旧爬虫与 PyQt 应用，收获最直观。
4. **先测量再优化**，**先测试再重构**。
5. **输出倒逼输入**：每天一篇笔记或博客。

---

*祝学习顺利！如需某一天的完整示例代码或某个方向的深入路线，可继续向我提问。*
