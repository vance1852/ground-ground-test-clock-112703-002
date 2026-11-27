"""公共入口兼容层。

全部分析能力的权威实现在 :mod:`reconcile`；本模块以 ``solution`` 这一常见
入口名再导出一次，方便 ``from solution import build_report, compare_reports``
之类的调用方式。命令行用法见 ``python3 analyze.py --help``。
"""

from __future__ import annotations

from reconcile import *  # noqa: F401,F403
import reconcile as _reconcile

__all__ = [name for name in dir(_reconcile) if not name.startswith("_")]


def main(argv=None):
    from analyze import main as _main
    return _main(argv)


if __name__ == "__main__":
    raise SystemExit(main())
