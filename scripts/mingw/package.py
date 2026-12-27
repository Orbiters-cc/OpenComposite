#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Makes the download Obelisk offers: the DLL with its licence and notices, and its whole source beside it. Publishes nothing.

  scripts/mingw/package.py <output folder> [--version <name>] [--jobs 2]

  Obelisk-OpenVR-<version>.tar.zst          bin/vrclient_x64.dll, LICENSE.txt, NOTICES.txt, SOURCE.txt, manifest.json
  Obelisk-OpenVR-<version>-source.tar.zst   this repository and the submodules that go into the DLL. The DLL is built from an unpacked copy of
                                            exactly this archive, so it is known to be complete.
  Obelisk-OpenVR-<version>.json             size and SHA-256 of both and of the manifest, for whoever offers them
  Obelisk-OpenVR-<version>-files.txt        every file and library part that went into the DLL, and under which notice (a record, not offered)

It stops when a file goes into the DLL that no entry of COMPONENTS stands for, or when a file names a copyright holder its entry does not.
Needs what build.sh needs, and zstd."""
import argparse, hashlib, io, json, os, pathlib, re, shutil, subprocess, sys, tarfile, tempfile

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
FORK = "https://github.com/Orbiters-cc/OpenComposite"
UPSTREAM, UPSTREAM_COMMIT = "https://gitlab.com/znixian/OpenOVR", "cff07db75c4823afe93ed7027b03d5f7bc86f164"
MODULES = {"libs/glm": "https://github.com/g-truc/glm", "libs/openxr-sdk": "https://github.com/KhronosGroup/OpenXR-SDK",
           "libs/vulkan-headers": "https://github.com/KhronosGroup/Vulkan-Headers"}
SDK = "libs/openxr-sdk/"
NOTES = "scripts/mingw/notices/"

# name, licence, whose and what; which files (a pattern of the whole path); which holders their notices may name; where the texts are ("path" or "path:first-last" lines)
COMPONENTS = [
    ("OpenComposite", "GPL-3.0-or-later", f"by Campbell Suter (ZNix) and the contributors of {UPSTREAM}, changed by Orbiters. The text is LICENSE.txt.",
     r"src/(DrvOpenXR|OCOVR|OpenOVR)/.*|build/(generated/[^/]*|CMakeFiles/.*|bin/.*)|src/assets/en_gb\.kb", None, []),
    ("OpenVR headers", "BSD-3-Clause", "by Valve Corporation, https://github.com/ValveSoftware/openvr. Also one function of its samples and the bones' names of its wiki.",
     r"src/OpenVRHeaders/.*|build/generated/interfaces/.*", r"Valve", ["LICENSE_OPENVR.txt"]),
    ("XR_OBELISK_take_picture", "MIT", "by Orbiters: one header, shared with Obelisk's VR runtime.",
     r"src/OpenOVR/Misc/xr_take_picture\.h", r"Orbiters", ["=Copyright (c) 2026 Orbiters", SDK + "LICENSES/MIT.txt"]),
    ("inih", "BSD-3-Clause", "by Ben Hoyt, https://github.com/benhoyt/inih",
     r"src/OpenOVR/Misc/ini\.[ch]", r"Ben Hoyt", ["LICENSE_INIH.txt"]),
    ("LodePNG", "Zlib", "by Lode Vandevenne, https://lodev.org/lodepng; without its encoder.",
     r"src/OpenOVR/Misc/lodepng\.(cpp|h)", r"Lode Vandevenne", ["OpenOVR/Misc/lodepng.h:9-30"]),
    ("debugbreak", "BSD-2-Clause", "by Scott Tsai, https://github.com/scottt/debugbreak",
     r"src/OpenOVR/Misc/debugbreak\.h", r"Scott Tsai", ["LICENCE_DEBUG_BREAK.txt"]),
    ("OpenXR loader and headers", "Apache-2.0 (headers and tables: Apache-2.0 or MIT)", "by The Khronos Group, Valve Corporation, LunarG and Collabora, https://github.com/KhronosGroup/OpenXR-SDK",
     r"src/libs/openxr-sdk/(include|src/common|src/loader|src/[^/]*)/?[^/]*|src/libs/openxr-sdk/include/openxr/.*|src/RuntimeExtensions/openxr_extension_helpers\.h|build/openxr/.*", r"Khronos|Valve|LunarG|Collabora", [SDK + "LICENSE"]),
    ("XR_MNDX_xdev_space", "BSL-1.0", "by Collabora: one header.",
     r"src/RuntimeExtensions/XR_MNDX_xdev_space\.h", r"Collabora", ["=Copyright 2023-2024, Collabora, Ltd.", SDK + "LICENSES/BSL-1.0.txt"]),
    ("JsonCpp", "MIT, or public domain", "by Baptiste Lepilleur and The JsonCpp Authors, https://github.com/open-source-parsers/jsoncpp",
     r"src/libs/openxr-sdk/src/external/jsoncpp/.*", r"Lepilleur|InfoTeCS", ["=Copyright (C) 2016 InfoTeCS JSC. All rights reserved.", SDK + "src/external/jsoncpp/LICENSE"]),
    ("OpenGL Mathematics (GLM)", "MIT", "by G-Truc Creation, https://github.com/g-truc/glm. Its noise functions are based on webgl-noise by Stefan Gustavson and Ashima Arts (MIT).",
     r"src/libs/glm/.*", r"G-Truc|Sun Microsystems", ["libs/glm/copying.txt", "libs/glm/glm/ext/scalar_ulp.inl:1-6"]),
    ("Vulkan headers", "Apache-2.0 or MIT", "by The Khronos Group, https://github.com/KhronosGroup/Vulkan-Headers. The text of Apache-2.0 is with the OpenXR loader.",
     r"src/libs/vulkan-headers/.*", r"Khronos", ["=Copyright 2014-2026 The Khronos Group Inc."]),
    ("Hand models", "CC-BY-4.0", "\"Oculus Hand Models\", Copyright 2017 Oculus VR, LLC. All rights reserved. https://developer.oculus.com/downloads/package/oculus-hand-models/ "
     "Turned by OpenComposite from Maya files into OBJ files, otherwise as they were. No warranty. https://creativecommons.org/licenses/by/4.0/",
     r"src/assets/(Left|Right)Hand\.obj", r"Oculus", []),
    ("Tracker model", "CC-BY-4.0", "\"HTC Vive Tracker\" by Marco_Romero, https://skfb.ly/67p6q. Turned by OpenComposite into an OBJ file. No warranty. https://creativecommons.org/licenses/by/4.0/",
     r"src/assets/ViveTracker3\.obj", None, []),
    ("Letters of the keyboard", "Apache-2.0", "from Roboto by Google Inc., https://github.com/googlefonts/roboto-2. Changed: Orbiters made a picture of its letters at one size (scripts/keyboard_letters.py).",
     r"src/assets/Roboto-40.*", None, ["=Copyright 2015 Google Inc. All Rights Reserved.", "assets/LICENSE_ROBOTO.txt"]),
    ("GCC's runtime libraries", "GPL-3.0-or-later with the GCC Runtime Library Exception 3.1", "by the Free Software Foundation: parts of libstdc++ and libgcc that every program built with GCC carries.",
     r"gcc/.*|mingw/include/stdarg\.h", r"Free Software Foundation|Dimov|Colvin|1994$|1996|1997$|1998$|1999$|Jungman", [NOTES + "gcc-runtime-exception.txt", NOTES + "gcc-library-parts.txt"]),
    ("winpthreads", "MIT and BSD-3-Clause", "by the mingw-w64 project and Lockless Inc.",
     r"mingw/(include/(pthread|sched|semaphore|pthread_.*)\.h|lib/libwinpthread\.a.*|lib/libpthread\.a.*)", r"mingw-w64|Lockless", [NOTES + "winpthreads.txt"]),
    ("MinGW-w64 runtime and headers", "ZPL-2.1, public domain and others", "by the mingw-w64 project and those named below, https://www.mingw-w64.org",
     r"mingw/.*", r"mingw-w64|CodeWeavers|Rico Schüller", [NOTES + "mingw-w64-runtime.txt"]),
]


def out_of(*command, **k):
    return subprocess.run(command, check=True, stdout=subprocess.PIPE, **k).stdout


def git(*a, at=ROOT):
    return out_of("git", "-C", str(at), *a).decode().strip()


def sha(data):
    return hashlib.sha256(data).hexdigest()


def pack(target, entries, when):
    """a .tar.zst that depends on nothing but its contents; entries: (name, bytes, mode), or (name, link target, None)"""
    raw = io.BytesIO()
    with tarfile.open(fileobj=raw, mode="w", format=tarfile.PAX_FORMAT) as tar:
        for name, data, mode in sorted(entries):
            t = tarfile.TarInfo(name)
            t.mtime = when
            if mode is None:
                t.type, t.linkname, t.mode = tarfile.SYMTYPE, data, 0o777
                tar.addfile(t)
            else:
                t.size, t.mode = len(data), mode
                tar.addfile(t, io.BytesIO(data))
    target.write_bytes(subprocess.run(["zstd", "-19", "-T1", "-q", "-c"], input=raw.getvalue(), stdout=subprocess.PIPE, check=True).stdout)


def source(prefix):
    """all of the repository as it is committed, and the submodules that are built"""
    for at, folder in [(ROOT, "")] + [(ROOT / m, m + "/") for m in MODULES]:
        for line in out_of("git", "-C", str(at), "ls-tree", "-r", "-z", "HEAD").decode().split("\0")[:-1]:
            (mode, kind, blob), name = line.split("\t")[0].split(), line.split("\t")[1]
            if kind != "blob":
                continue  # a submodule
            data = out_of("git", "-C", str(at), "cat-file", "blob", blob)
            yield (prefix + folder + name, data.decode(), None) if mode == "120000" else (prefix + folder + name, data, 0o755 if mode == "100755" else 0o644)


def went_in(src, build):
    """what the compiler read and what the linker took, by names that say whose it is: {name: file or None}"""
    compiler = pathlib.Path(out_of("x86_64-w64-mingw32-g++", "-print-libgcc-file-name").decode().strip()).resolve().parent
    sysroot = pathlib.Path(out_of("x86_64-w64-mingw32-g++", "-print-file-name=libmingw32.a").decode().strip()).resolve().parents[1]

    def named(path):
        path = pathlib.Path(os.path.realpath(build / path))
        for base, name in ((src, "src/"), (build, "build/"), (compiler, "gcc/"), (sysroot / "include/c++", "gcc/c++/"), (sysroot, "mingw/")):
            try:
                rest = str(path.relative_to(base))
            except ValueError:
                continue
            if name == "mingw/" and re.match(r"lib/lib(stdc\+\+|supc\+\+|gcc)", rest):
                name = "gcc/"
            return name + rest, path
        return "elsewhere" + str(path), path
    found = {}
    for line in out_of("ninja", "-C", str(build), "-t", "deps").decode().splitlines():
        if line.startswith("    "):
            name, path = named(line.strip())
            found[name] = path
    for line in out_of("ninja", "-C", str(build), "-t", "inputs", "bin/vrclient_x64.dll").decode().splitlines():
        if re.search(r"\.(c|cpp|rc|lib|S)$", line):
            name, path = named(line.strip())
            found[name] = path
    for m in re.finditer(r'"\.\./(assets/[^"]+)"', (src / "OpenOVR/resources.rc").read_text()):  # (what windres reads is not in ninja's list)
        found["src/" + m.group(1)] = src / m.group(1)
    for m in re.finditer(r"^ \.\S+\s+0x[0-9a-f]+\s+0x([0-9a-f]+) (\S.*?)(?:\((.*)\))?$", (build / "link.map").read_text(errors="replace").split("Linker script and memory map")[1], re.M):
        if int(m.group(1), 16) and m.group(2) != "dll stuff":
            name, path = named(m.group(2))
            if not name.startswith("build/"):  # (our own objects are there as sources)
                found[name + (f"({m.group(3)})" if m.group(3) else "")] = None
    return found


def sort_out(found):
    """{component: [its files]}; whatever nobody stands for is an error"""
    theirs, wrong = {c[0]: [] for c in COMPONENTS}, []
    order = sorted(COMPONENTS, key=lambda c: c[0] == "OpenComposite")  # single files of others lie in its folders
    for name, path in sorted(found.items()):
        c = next((c for c in order if re.fullmatch(c[3], name)), None)
        if not c:
            wrong.append(f"{name}: nobody stands for it")
            continue
        theirs[c[0]].append(name)
        if path is None or path.suffix in (".png", ".sfn", ".lib", ".kb"):
            continue
        for line in re.findall(r"(?im)^.*(?:copyright\b.*\b(?:19|20)\d\d|copyright \(c\)|\(c\) *(?:19|20)\d\d).*$", path.read_text(errors="replace")):
            if not re.search(c[4] or r"(?!)", line.strip()):
                wrong.append(f"{name}: a holder that \"{c[0]}\" does not name: {line.strip()[:150]}")
    wrong += [f"{name}: stands for nothing that went in" for name, files in theirs.items() if not files]
    if wrong:
        sys.exit("The notices are not complete:\n  " + "\n  ".join(wrong))
    return theirs


def text(where):
    if where.startswith("="):
        return where[1:]
    path, _, lines = where.partition(":")
    t = (ROOT / path).read_text(encoding="utf-8", errors="replace").splitlines()
    if lines:
        a, b = map(int, lines.split("-"))
        t = t[a - 1: b]
    return "\n".join(t).strip("\n")


def notices(version, commit, day):
    rule = "=" * 100
    out = [f"""NOTICES for Obelisk-OpenVR {version}

bin/vrclient_x64.dll is OpenComposite, a program that takes the calls a game makes to SteamVR and gives them to an OpenXR runtime.
THIS IS A CHANGED VERSION. Orbiters changed it for Obelisk between 2026-12-27 and {day}; the changes are the commits after {UPSTREAM_COMMIT[:12]}
up to {commit[:12]} at {FORK}. The original is at {UPSTREAM}; its authors have nothing to do with this version and cannot help with it.

It is free software under the GNU General Public License, version 3 or later (LICENSE.txt), and comes with NO WARRANTY. SOURCE.txt says where its source is.
OpenVR, SteamVR, Oculus, HTC Vive, Roboto and OpenXR are names of their owners, who have not approved of this.

The DLL also contains, wholly or in part:
"""]
    out += [f"  {i}. {c[0]}: {c[1]}" for i, c in enumerate(COMPONENTS[1:], 1)]
    for i, (name, licence, whose, _, _, texts) in enumerate(COMPONENTS[1:], 1):
        out += ["", rule, f"{i}. {name}", f"   {licence}", f"   {whose}", rule, ""]
        out += ["\n\n".join(text(t) for t in texts) or "(No further text is asked for.)"]
    return "\n".join(out) + "\n"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("out", type=pathlib.Path)
    ap.add_argument("--version")
    ap.add_argument("--jobs", default="2")
    a = ap.parse_args()
    if git("status", "--porcelain", "--ignore-submodules=untracked"):
        sys.exit("There are changes that are not committed: the source would not be the DLL's.")
    commit, (when, day) = git("rev-parse", "HEAD"), git("log", "-1", "--date=short", "--format=%ct %cd").split()
    version = a.version or f"{day.replace('-', '')}-{commit[:7]}"
    if not re.fullmatch(r"[0-9A-Za-z][0-9A-Za-z.-]*", version):
        sys.exit("A version is letters, digits, dots and dashes.")
    modules = {m: git("rev-parse", "HEAD", at=ROOT / m) for m in MODULES}
    for m, c in modules.items():
        if git("rev-parse", f"HEAD:{m}") != c:
            sys.exit(f"{m} is not at the commit this repository names")
    a.out.mkdir(parents=True, exist_ok=True)
    name = f"Obelisk-OpenVR-{version}"
    sources = a.out / f"{name}-source.tar.zst"
    pack(sources, source(f"{name}-source/"), int(when))
    print("source packed", flush=True)

    with tempfile.TemporaryDirectory(prefix="ocpack-") as tmp:
        tmp = pathlib.Path(tmp).resolve()
        raw = subprocess.run(["zstd", "-dqc", str(sources)], stdout=subprocess.PIPE, check=True).stdout
        with tarfile.open(fileobj=io.BytesIO(raw)) as tar:
            tar.extractall(tmp)
        src, build = tmp / f"{name}-source", tmp / "build"
        if subprocess.run([sys.executable, str(src / "scripts/keyboard_letters.py"), "--check"]).returncode:
            sys.exit(1)
        done = subprocess.run([str(src / "scripts/mingw/build.sh"), str(build), a.jobs], env=dict(os.environ, OC_VERSION=commit[:12]), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        if done.returncode:
            sys.exit("The packed source does not build:\n" + done.stdout[-3000:])
        dll = (build / "bin/vrclient_x64.dll").read_bytes()
        for word in {str(tmp), str(pathlib.Path.home()), str(ROOT)}:
            if word.encode() in dll:
                sys.exit(f"The DLL names a folder of this computer: {word}")
        theirs = sort_out(went_in(src, build))
    print(f"built from it; {sum(map(len, theirs.values()))} files and parts, each under one of {len(theirs)} notices", flush=True)

    files = {
        "bin/vrclient_x64.dll": dll,
        "LICENSE.txt": (ROOT / "LICENSE.txt").read_bytes(),
        "NOTICES.txt": notices(version, commit, day).encode(),
        "SOURCE.txt": f"""The source of bin/vrclient_x64.dll

As one archive, offered at the same place as this one, with everything that is needed but the compiler:
  {FORK}/releases/tag/{version}
  {sources.name}
  {sources.stat().st_size} bytes, SHA-256 {sha(sources.read_bytes())}

As repositories:
  {FORK}
    commit {commit}
{''.join(f'  {MODULES[m]}{chr(10)}    commit {c} (in {m}){chr(10)}' for m, c in modules.items())}
To build it: scripts/mingw/build.sh <folder>, with OC_VERSION={commit[:12]}. This one was built with
  {out_of('x86_64-w64-mingw32-g++', '--version').decode().splitlines()[0]}
(The submodule libs/libunwind is for Linux only and not in this DLL.)
""".encode()}
    manifest = {"name": "Obelisk-OpenVR", "version": version, "commit": commit, "files": {n: {"size": len(d), "sha256": sha(d)} for n, d in sorted(files.items())}}
    files["manifest.json"] = (json.dumps(manifest, indent=1) + "\n").encode()
    archive = a.out / f"{name}.tar.zst"
    pack(archive, [(f"{name}/{n}", d, 0o644) for n, d in files.items()], int(when))
    offer = {"version": version, "commit": commit, "tag": f"{FORK}/releases/tag/{version}", "manifest": sha(files["manifest.json"]),
             **{k: {"file": f.name, "size": f.stat().st_size, "sha256": sha(f.read_bytes())} for k, f in (("archive", archive), ("source", sources))}}
    (a.out / f"{name}.json").write_text(json.dumps(offer, indent=1) + "\n")
    (a.out / f"{name}-files.txt").write_text("".join(f"{c}\n" + "".join(f"  {f}\n" for f in v) for c, v in theirs.items()))
    print(json.dumps(offer, indent=1))


if __name__ == "__main__":
    main()
