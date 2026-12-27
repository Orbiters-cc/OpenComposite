"""Methods that return a struct, as Microsoft's compiler lays them out.

A program's OpenVR header is compiled by MSVC, where a method that returns a struct takes `this` first and the place for the result second,
whatever the struct's size. GCC takes them the other way round, and gives small structs back in a register: a call through such a vtable
writes over the object. So for GCC these methods are declared as what they are for MSVC: one more pointer first, given back.

IVRSystem's GetProjectionMatrix, GetEyeToHeadTransform and GetHiddenAreaMesh are among them, which every game calls."""
import re

STRUCTS = "HmdMatrix34_t|HmdMatrix44_t|HiddenAreaMesh_t|HmdColor_t|DistortionCoordinates_t"
_plain = re.compile(rf"\bvirtual\s+((?:vr::)?(?:{STRUCTS}))\s+(\w+)\s*\(\s*([^;]*?)\s*\)\s*=\s*0\s*;")
_changed = re.compile(rf"\bvirtual ((?:vr::)?(?:{STRUCTS})) \*(\w+)\(\1 \*oc_ret(?:, )?([^;]*?)\) = 0;")


def returns_struct(func):
    return re.fullmatch(rf"(?:vr::)?(?:\w+::)?(?:{STRUCTS})", func.return_type) is not None


def change_header(text):
    return _plain.sub(lambda m: f"virtual {m[1]} *{m[2]}({m[1]} *oc_ret{', ' if m[3] and m[3] != 'void' else ''}{'' if m[3] == 'void' else m[3]}) = 0;", text)


def restore(line):
    """What the header said, for the parser."""
    return _changed.sub(lambda m: f"virtual {m[1]} {m[2]}({m[3]}) = 0;", line)
