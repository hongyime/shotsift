# ShotSift v0.3 acceptance — 2026-12-11 (linux)
Verdict: PASS
Python 3.13.5 · rawpy 0.28.0 (LibRaw 0.22.2) · Machine: prawn-l390

## Automated gate
- lint: ok (0.1s, exit 0)
- unit+integration: ok (19.6s, exit 0)
- e2e: ok (23.5s, exit 0)
- perf: ok (154.3s, exit 0)
- raw: ok (107.4s, exit 0)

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
shotsift/export/tiff.py              33      6      4      2    78%   31-32, 43-48
shotsift/library/cache.py            52      2     10      1    95%   22-23, 63->65
shotsift/library/filenames.py        37      1     16      1    96%   39
shotsift/library/moves.py            73      2     20      0    98%   61-62
shotsift/library/paths.py            22      4      8      2    80%   15-16, 25-26
shotsift/library/score_cache.py      43      5      8      3    84%   20-21, 40, 48, 55->53, 58
shotsift/library/session.py         254     19     68     12    90%   115->122, 120-121, 241-242, 244-245, 289->299, 292-293, 314->316, 378, 398->372, 402-404, 427->420, 459, 472->453, 475-477, 523-529, 535->513
-----------------------------------------------------------------------------
TOTAL                              1868    172    526     76    89%

11 files skipped due to complete coverage.
Required test coverage of 85.0% reached. Total coverage: 88.97%
104 passed, 9 deselected, 32 warnings in 17.89s
/usr/lib/python3.13/collections/__init__.py:450: ResourceWarning: unclosed database in <sqlite3.Connection object at 0x7fbe837e4400>
  @classmethod
ResourceWarning: Enable tracemalloc to get the object allocation traceback
/usr/lib/python3.13/collections/__init__.py:450: ResourceWarning: unclosed database in <sqlite3.Connection object at 0x7fbe837e4b80>
  @classmethod
ResourceWarning: Enable tracemalloc to get the object allocation traceback
/usr/lib/python3.13/collections/__init__.py:450: ResourceWarning: unclosed database in <sqlite3.Connection object at 0x7fbe7f789300>
  @classmethod
ResourceWarning: Enable tracemalloc to get the object allocation traceback
/usr/lib/python3.13/collections/__init__.py:450: ResourceWarning: unclosed database in <sqlite3.Connection object at 0x7fbe7f78b6a0>
  @classmethod
ResourceWarning: Enable tracemalloc to get the object allocation traceback
```
### e2e
```
.......                                                                  [100%]
7 passed, 106 deselected in 22.46s
```
### perf
```
.                                                                        [100%]
1 passed, 112 deselected in 153.03s (0:02:33)
```
### raw
```
.                                                                        [100%]
1 passed, 112 deselected in 106.02s (0:01:46)
```
