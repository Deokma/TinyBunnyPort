# Ren'Py 8.4 -> 8.3.4 compiled script bridge for Tiny Bunny.
#
# Keep this file pure ASCII: the engine opens .rpe.py files with the locale's
# encoding, and a stray byte here would stop the game before it can even report
# an error.
#
# Tiny Bunny ships only compiled scripts, built by Ren'Py 8.4.0. PortMaster's
# renpy_8.3.4 runtime is the only one that reaches this device's Mali driver.
# Both engines use rpyc format constant 5003000 and CPython 3.12, but 8.4 changed
# what is inside the pickles, so the engine rejects 208 of the game's 210 scripts
# (and load_file swallows the reason):
#
#   - Node state: 8.4 compresses `name` into _name / name_version / name_serial,
#     adds col_offset, and omits every slot still at its class default.
#   - PyCode state: 7-tuple (.., py, hashcode, col_offset) rather than 5-tuple.
#   - renpy.astsupport.PyExpr: new module; (s, filename, linenumber, py,
#     hashcode, column) rather than renpy.ast.PyExpr(s, filename, linenumber, py).
#   - renpy.lexer.GroupedLine: new 5-field tuple; 8.3.4's Lexer wants plain
#     (filename, number, text, block) tuples.
#
# scripts/rpyc_class_audit.py and scripts/rpyc_schema_audit.py are what proved
# that this list is complete. Nothing here changes how 8.3.4 runs a script: it
# only rebuilds the objects 8.3.4 would have built itself.
#
# The engine runs game/*.rpe.py at the top of renpy.main.main(), before it loads
# any script. .rpy files would be too late: tl/None/common loads first.

import ast
import builtins
import sys
import types

import renpy
import renpy.ast
import renpy.python


# --- renpy.astsupport.PyExpr ------------------------------------------------

# Builds the expression directly instead of through renpy.ast.PyExpr's __new__,
# which queues it for precompilation at load. This game has 153,000 expressions,
# and precompiling them all takes more memory than a 1 GB device can spare. They
# still compile on first use, as py_eval does for any expression not in the cache.
PyExpr = renpy.ast.PyExpr
new_str = str.__new__


def make_pyexpr(s, filename, linenumber, py=3, hashcode=None, column=0):
    rv = new_str(PyExpr, s)
    rv.filename = filename
    rv.linenumber = linenumber
    rv.py = py
    return rv


astsupport = types.ModuleType("renpy.astsupport")
astsupport.PyExpr = make_pyexpr
sys.modules["renpy.astsupport"] = astsupport
renpy.astsupport = astsupport


# --- renpy.lexer.GroupedLine ------------------------------------------------

class GroupedLine(tuple):

    def __new__(cls, filename, number, indent, text, block):
        return (filename, number, text, block)


renpy.lexer.GroupedLine = GroupedLine


# --- renpy.ast.PyCode --------------------------------------------------------

def pycode_setstate(self, state):
    self.source = state[1]
    self.location = state[2]
    self.mode = state[3]
    self.py = state[4] if len(state) > 4 else 2
    self.bytecode = None

    if renpy.game.script.record_pycode:
        renpy.game.script.all_pycode.append(self)


renpy.ast.PyCode.__setstate__ = pycode_setstate


# --- renpy.ast.Node ----------------------------------------------------------

# 8.4 class defaults that are not None, from the annotations in 8.4's ast.py.
# A list here means a fresh empty list.
DEFAULTS_84 = {
    "Say": {"interact": True, "rollback": "normal", "explicit_identifier": False},
    "Label": {"hide": False},
    "Python": {"store": "store", "hide": False},
    "EarlyPython": {"store": "store", "hide": False},
    "Transform": {"store": "store"},
    "ShowLayer": {"layer": "master"},
    "Scene": {"layer": "master"},
    "Camera": {"layer": "master"},
    "Call": {"expression": False, "global_label": ""},
    "Menu": {"has_caption": False, "rollback": "force"},
    "Jump": {"expression": False, "global_label": ""},
    "UserStatement": {"block": [], "translatable": False, "translation_relevant": False, "rollback": "normal", "subparses": []},
    "Define": {"store": "store", "operator": "="},
    "Default": {"store": "store"},
}

# Slots to leave alone rather than default to None:
#   statement_start: read only through getattr(node, "statement_start", node).
#   block on TranslateSay: 8.3.4's own __init__ never sets it.
#   init_priority: 8.3.4's UserStatement.__new__ sets its own default of 0.
NOT_DEFAULTED = {"statement_start", "init_priority"}
NOT_DEFAULTED_BY_CLASS = {"TranslateSay": {"block"}}

# What 8.4 stores that 8.3.4 has no use for (or rebuilds into `name`).
NOT_IN_834 = {"_name", "name_version", "name_serial", "col_offset", "init_offset"}

node_defaults = {}


def defaults_for(cls):
    rv = {}

    for base in reversed(cls.__mro__):
        slots = base.__dict__.get("__slots__", ())
        skip = NOT_DEFAULTED | NOT_DEFAULTED_BY_CLASS.get(cls.__name__, set())

        for slot in slots:
            if slot not in skip:
                rv[slot] = None

    for base in reversed(cls.__mro__):
        rv.update(DEFAULTS_84.get(base.__name__, {}))

    # The state always supplies these on a pickle written by 8.3.4 itself, and
    # the "name" branch below supplies it on one written by 8.4.
    rv.pop("name", None)

    node_defaults[cls] = rv
    return rv


def node_setstate(self, state):

    if isinstance(state, tuple):
        dict_state, slots = state

        if dict_state:
            if slots:
                slots = dict(slots)
                slots.update(dict_state)
            else:
                slots = dict_state
    else:
        slots = state

    cls = self.__class__

    defaults = node_defaults.get(cls)
    if defaults is None:
        defaults = defaults_for(cls)

    for k, v in defaults.items():
        if k not in slots:
            setattr(self, k, [] if v.__class__ is list else v)

    if "name" not in slots:
        name = slots.get("_name")

        if (name is None) and ("name_version" in slots):
            name = (slots.get("filename"), slots["name_version"], slots.get("name_serial", 0))

        self.name = name

    for k, v in slots.items():
        if k not in NOT_IN_834:
            setattr(self, k, v)


renpy.ast.Node.__setstate__ = node_setstate


# --- layeredimage statements --------------------------------------------------

# 8.4 rewrote 00layeredimage, so a pickled store.layeredimage.RawLayeredImage has
# a different shape from what 8.3.4's own execute_layeredimage reads (the other
# statements' parsed data is unchanged: 000statements.rpy only got reformatted).
# These statements keep their source in `block`, and with parsed = None 8.3.4
# re-parses them itself, through its path for statements from before 7.3.

def userstatement_setstate(self, state):
    node_setstate(self, state)

    if self.line and self.line.startswith("layeredimage"):
        self.parsed = None


renpy.ast.UserStatement.__setstate__ = userstatement_setstate


# --- indented python blocks ---------------------------------------------------

# 8.4's lexer keeps a python block's real indentation and dedents it afterwards,
# which can't work when the block holds a column-0 line such as shader code in a
# multi-line string. 8.4's py_compile copes by parsing "if True:\n" + source and
# then unwrapping the tree (dedenting by hand would corrupt those strings).
# renpy.python calls compile() by plain name, so this applies the same step at
# the same point, without touching 8.3.4's py_compile.

def compile_indented(source, filename, mode, flags=0, dont_inherit=False, *args, **kwargs):

    if (flags & ast.PyCF_ONLY_AST) and isinstance(source, str) and (source[:1] == " ") and (mode != "eval"):
        tree = builtins.compile("if True:\n" + source, filename, mode, flags, dont_inherit, *args, **kwargs)
        tree.body = tree.body[0].body
        ast.increment_lineno(tree, -1)
        return tree

    return builtins.compile(source, filename, mode, flags, dont_inherit, *args, **kwargs)


renpy.python.compile = compile_indented


# --- SnowBlossom(distribution=, animation=) -----------------------------------

# 8.4 added both keywords. All 378 of the game's calls pass distribution="linear",
# which is the random.uniform 8.3.4's particles already use, and none passes
# animation, whose default is 8.3.4's behaviour. So they can be accepted as is.
# The store copied its names from defaultstore before this file runs.
snowblossom_834 = renpy.display.particle.SnowBlossom


def snowblossom(d, count=10, border=50, xspeed=(20, 50), yspeed=(100, 200), start=0, fast=False, horizontal=False, distribution="linear", animation=False):
    return snowblossom_834(d, count, border, xspeed, yspeed, start, fast, horizontal)


renpy.display.particle.SnowBlossom = snowblossom
renpy.defaultstore.SnowBlossom = snowblossom
renpy.python.store_dicts["store"]["SnowBlossom"] = snowblossom


# --- config.voice_callbacks --------------------------------------------------

# New in 8.4, and the game uses it to duck the music under voice lines. 8.4 calls
# each callback with ("play" | "stop", voice_info), and itself detects the end of
# a line from a periodic callback. Watching the voice channel the same way gives
# the same sequence: a new line is "stop" for the old one, then "play".
renpy.config.voice_callbacks = []

voice_playing = [None]


def invoke_voice_callbacks(event):
    for callback in renpy.config.voice_callbacks:
        callback(event, None, _unknown_kwarg=True)


def voice_periodic():
    playing = renpy.audio.music.get_playing(channel="voice")

    if playing == voice_playing[0]:
        return

    if voice_playing[0] is not None:
        invoke_voice_callbacks("stop")

    voice_playing[0] = playing

    if playing is not None:
        invoke_voice_callbacks("play")


renpy.config.periodic_callbacks.append(voice_periodic)
