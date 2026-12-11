# ShotSift v0.3 acceptance — 2026-12-11 (linux)
Verdict: PASS
Python 3.13.5 · rawpy 0.28.0 (LibRaw 0.22.2) · Machine: prawn-l390

## Automated gate
- lint: ok (0.1s, exit 0)
- unit+integration: ok (13.2s, exit 0)
- e2e: ok (13.4s, exit 0)
- perf: ok (145.4s, exit 0)
- raw: ok (78.2s, exit 0)

## RAW compatibility matrix

| file | listed | preview | capture time | tiff | resolve |
|---|---|---|---|---|---|
| canon_250d | True | True | 2019-09-13T14:35:24 (pyexiv2) | True | True |
| canon_250d_craw | True | True | 2019-09-13T14:36:29 (pyexiv2) | True | True |
| canon_6d | True | True | 2017-01-08T11:18:13 (pyexiv2) | True | False |
| fuji_xt2 | True | True | 2017-01-14T17:43:41 (pyexiv2) | True | True |
| iphone8 | True | True | 2018-11-07T14:43:14 (pyexiv2) | True | True |
| nikon_d750 | True | True | 2017-01-15T21:38:27 (pyexiv2) | True | True |
| nikon_z9_he | True | True | 2022-02-05T13:48:11 (pyexiv2) | False | True |
| pixel4a | True | True | 2020-11-21T11:02:51 (pyexiv2) | True | True |
| sony_a7m2 | True | True | 2016-02-15T12:53:49 (pyexiv2) | True | False |
| sony_a7m3 | True | True | 2018-03-14T10:42:42 (pyexiv2) | True | False |

## Output tails
### lint
```
All checks passed!
```
### unit+integration
```
shotsift/library/session.py         220     11     60     11    91%   115->122, 120-121, 241-242, 244-245, 277->279, 304, 325->299, 351->344, 381, 393->376, 441-447, 453->431
-----------------------------------------------------------------------------
TOTAL                              1727    190    494     86    86%

11 files skipped due to complete coverage.
Required test coverage of 85.0% reached. Total coverage: 86.49%
66 passed, 8 deselected, 16 warnings in 11.75s
/usr/lib/python3.13/collections/__init__.py:452: ResourceWarning: unclosed database in <sqlite3.Connection object at 0x7fab49d94130>
  result = tuple_new(cls, iterable)
ResourceWarning: Enable tracemalloc to get the object allocation traceback
/usr/lib/python3.13/collections/__init__.py:452: ResourceWarning: unclosed database in <sqlite3.Connection object at 0x7fab49d94f40>
  result = tuple_new(cls, iterable)
ResourceWarning: Enable tracemalloc to get the object allocation traceback
/usr/lib/python3.13/ast.py:50: ResourceWarning: unclosed database in <sqlite3.Connection object at 0x7fab54edf790>
  return compile(source, filename, mode, flags,
ResourceWarning: Enable tracemalloc to get the object allocation traceback
/usr/lib/python3.13/ast.py:50: ResourceWarning: unclosed database in <sqlite3.Connection object at 0x7fab4ddb1990>
  return compile(source, filename, mode, flags,
ResourceWarning: Enable tracemalloc to get the object allocation traceback
/usr/lib/python3.13/ast.py:50: ResourceWarning: unclosed database in <sqlite3.Connection object at 0x7fab49d94b80>
  return compile(source, filename, mode, flags,
ResourceWarning: Enable tracemalloc to get the object allocation traceback
/usr/lib/python3.13/ast.py:50: ResourceWarning: unclosed database in <sqlite3.Connection object at 0x7fab49d96200>
  return compile(source, filename, mode, flags,
ResourceWarning: Enable tracemalloc to get the object allocation traceback
```
### e2e
```
......                                                                   [100%]
6 passed, 68 deselected in 12.22s
```
### perf
```
.                                                                        [100%]
1 passed, 73 deselected in 144.26s (0:02:24)
```
### raw
```
.                                                                        [100%]
1 passed, 73 deselected in 77.10s (0:01:17)
```
