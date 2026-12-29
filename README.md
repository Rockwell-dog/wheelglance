# Wheelglance

Review what changed in a Python wheel **before publishing it**. A new build can pass every source test and still leave out a type marker, template or CLI command. Wheelglance compares the two archives directly, without installing either package.

Python 3.9+ · MIT · standard library only · [中文说明](#中文说明)

## Try a broken release

Run these commands from the checkout. No build tools or network connection needed.

```sh
python3 demo.py
python3 -m unittest -v
```

The demo creates two temporary fixtures and checks that the default release gate catches removals.

```text
"toy"  "1.0" -> "1.1"
review  python     "Requires-Python"  ">=3.9" -> ">=3.11"
removed entry      "[console_scripts] toy"  "toy:run" -> null
removed file       "toy/py.typed"
review  dependency "rich>=13"  (+)
```

Here the new package loses a command and type information. Check the build configuration before publishing. Also verify that raising the Python requirement and adding a dependency were intentional.

## Compare your builds

Use matching platform builds of the same distribution. Pass the previous release first and the candidate second.

```sh
python3 wheelglance.py old.whl new.whl
python3 wheelglance.py old.whl new.whl --json --fail-on review > report.json
```

Or install the checkout into a virtual environment with `python -m pip install .` and run `wheelglance --help`. Installation may download build tools. The comparison itself runs offline.

| --fail-on | Exit 1 when the report contains |
| --- | --- |
| removed (default) | A file or entry point disappeared |
| review | Any removal, redirected entry point, changed dependency, Python constraint or wheel tag |
| any | Any tracked change, including added files or entry points |
| never | No changes trigger failure. Use for reports only |

Exit 0 means the threshold was not met. Exit 2 means invalid arguments, incompatible distribution names or unreadable input. Keep exit 2 blocking in CI.

## In a release workflow

Place a reviewed copy of `wheelglance.py` in your tooling directory. After fetching one baseline and building one candidate, insert a step before publication.

```yaml
- name: Review wheel contents
  run: python tools/wheelglance.py baseline/*.whl dist/*.whl --fail-on review --json > wheel-report.json
```

The JSON object has `schema` (currently 1), `name`, `baseline`, `candidate` and a deterministic `changes` array. Each change has a level, category, key and nullable before/after values. A requirement edit appears as two review rows. Treat report values as untrusted text.

## Scope

- Compares payload paths, entry points in all groups, Requires-Dist, Requires-Python and WHEEL tags. Ignores version-only changes, normalizes the versioned .data prefix and excludes .dist-info from payload paths.
- Compares literal requirement strings, without resolving dependencies. Equivalent formatting changes can be reported. A removed file may be intentional.
- Does not compare file contents, inspect Python APIs, check signatures or validate the full wheel specification. Equal reports do not guarantee compatibility.
- Reads the ZIP directory and selected metadata (2 MiB per metadata file). Use resource limits for untrusted builds. Reports may contain internal package names or dependency URLs. Review before sharing.

## Contributing

Please include a synthetic fixture and a failing test for each new case. Run `python -m unittest -v` and `python demo.py`. Keep the core offline and the JSON schema backward compatible. For sensitive reports, use GitHub private vulnerability reporting if available and avoid posting private wheels in issues.

## 中文说明

Wheelglance 在发布前对比同一 Python 项目的两个 wheel 包，检查文件、命令入口、依赖、Python 版本要求和兼容性标签。无需安装待检查的软件包。

在项目目录执行 `python3 demo.py` 查看漏打包示例。执行 `python3 wheelglance.py 旧版.whl 新版.whl` 比较自己的构建产物。默认发现文件或入口丢失时返回 1，读取错误返回 2。使用 `--fail-on review` 可把依赖等变化也列为需要人工确认的事项。工具不比较文件内容，无法保证接口兼容。公开报告前请检查是否含有内部地址。
