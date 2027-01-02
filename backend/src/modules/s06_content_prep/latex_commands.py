"""The LaTeX commands a record's maths may use, with what each one prints.

The web app renders a record with KaTeX, so every command here must be one that KaTeX knows. It was measured with the
version of ``web/package.json`` (0.19.4): each name below, with the arguments it needs, renders without an error.
"""

GREEK = {
    "alpha": "α", "beta": "β", "gamma": "γ", "delta": "δ", "epsilon": "ε", "varepsilon": "ε", "zeta": "ζ", "eta": "η",
    "theta": "θ", "vartheta": "θ", "iota": "ι", "kappa": "κ", "varkappa": "κ", "lambda": "λ", "mu": "μ", "nu": "ν", "xi": "ξ",
    "omicron": "ο", "pi": "π", "varpi": "π", "rho": "ρ", "varrho": "ρ", "sigma": "σ", "varsigma": "ς", "tau": "τ",
    "upsilon": "υ", "phi": "φ", "varphi": "φ", "chi": "χ", "psi": "ψ", "omega": "ω",
    "Alpha": "Α", "Beta": "Β", "Gamma": "Γ", "Delta": "Δ", "Epsilon": "Ε", "Zeta": "Ζ", "Eta": "Η", "Theta": "Θ", "Iota": "Ι",
    "Kappa": "Κ", "Lambda": "Λ", "Mu": "Μ", "Nu": "Ν", "Xi": "Ξ", "Omicron": "Ο", "Pi": "Π", "Rho": "Ρ", "Sigma": "Σ",
    "Tau": "Τ", "Upsilon": "Υ", "Phi": "Φ", "Chi": "Χ", "Psi": "Ψ", "Omega": "Ω",
}  # fmt: skip

SYMBOLS = {
    # operations and relations
    "times": "×", "div": "÷", "cdot": "·", "pm": "±", "mp": "∓", "ast": "*", "star": "⋆", "bullet": "·", "oplus": "⊕",
    "otimes": "⊗", "neq": "≠", "ne": "≠", "leq": "≤", "le": "≤", "geq": "≥", "ge": "≥", "leqslant": "≤", "geqslant": "≥",
    "lt": "<", "gt": ">", "ll": "≪", "gg": "≫", "approx": "≈", "equiv": "≡", "cong": "≅", "sim": "∼", "simeq": "≃",
    "propto": "∝", "doteq": "≐",
    # sets and logic
    "in": "∈", "notin": "∉", "ni": "∋", "subset": "⊂", "supset": "⊃", "subseteq": "⊆", "supseteq": "⊇", "nsubseteq": "⊈",
    "cup": "∪", "cap": "∩", "setminus": "∖", "emptyset": "∅", "varnothing": "∅", "forall": "∀", "exists": "∃", "neg": "¬",
    "lnot": "¬", "land": "∧", "wedge": "∧", "lor": "∨", "vee": "∨", "therefore": "∴", "because": "∵",
    # analysis
    "infty": "∞", "int": "∫", "iint": "∬", "oint": "∮", "sum": "∑", "prod": "∏", "partial": "∂", "nabla": "∇", "prime": "'",
    # geometry
    "angle": "∠", "measuredangle": "∡", "triangle": "△", "bigtriangleup": "△", "square": "□", "Box": "□", "parallel": "∥",
    "nparallel": "∦", "perp": "⊥", "circ": "◦", "degree": "°", "bigcirc": "◯", "diamond": "⋄",
    # arrows
    "to": "→", "rightarrow": "→", "leftarrow": "←", "gets": "←", "leftrightarrow": "↔", "longrightarrow": "→",
    "longleftarrow": "←", "longleftrightarrow": "↔", "Rightarrow": "⇒", "Leftarrow": "⇐", "Leftrightarrow": "⇔",
    "Longrightarrow": "⇒", "Longleftrightarrow": "⇔", "implies": "⇒", "impliedby": "⇐", "iff": "⇔", "mapsto": "↦",
    "uparrow": "↑", "downarrow": "↓", "updownarrow": "↕", "nearrow": "↗", "searrow": "↘", "rightharpoonup": "⇀",
    "leftharpoonup": "↼", "rightleftharpoons": "⇌",
    # brackets and lines
    "mid": "|", "nmid": "∤", "vert": "|", "lvert": "|", "rvert": "|", "Vert": "∥", "lVert": "∥", "rVert": "∥",
    "langle": "⟨", "rangle": "⟩", "lfloor": "⌊", "rfloor": "⌋", "lceil": "⌈", "rceil": "⌉", "lbrace": "{", "rbrace": "}",
    "lbrack": "[", "rbrack": "]", "backslash": "\\",
    # dots, letters and marks
    "ldots": "...", "dots": "...", "cdots": "...", "vdots": "...", "ddots": "...", "dotsc": "...", "dotsb": "...",
    "colon": ":", "surd": "√", "Re": "ℜ", "Im": "ℑ", "ell": "ℓ", "hbar": "ℏ", "aleph": "ℵ", "checkmark": "✓",
    "imath": "ı", "jmath": "ȷ", "dagger": "†",
}  # fmt: skip

FUNCTIONS = frozenset(
    "sin cos tan cot sec csc arcsin arccos arctan sinh cosh tanh coth ln log lg exp lim limsup liminf max min sup inf "
    "gcd det dim deg arg ker Pr".split()
)
"""Upright names that print their own letters. ``Arg`` is not one of them: write ``\\operatorname{Arg}``."""

STRUCTURE = frozenset(
    # fractions, brackets, layout
    "frac dfrac tfrac cfrac binom dbinom tbinom left right middle big Big bigg Bigg bigl bigr Bigl Bigr biggl biggr Biggl "
    "Biggr limits nolimits displaystyle textstyle scriptstyle scriptscriptstyle substack hline quad qquad enspace thinspace "
    "negthinspace phantom hphantom vphantom smash mathstrut nobreakspace "
    # fonts
    "text textrm textbf textit textup textnormal mathrm mathbf mathit mathsf mathtt mathcal mathbb mathfrak mathscr "
    "boldsymbol bm bold operatorname operatorname* mathop mathbin mathrel mathord "
    # marks over, under and through
    "overline underline bar hat widehat tilde widetilde dot ddot dddot acute grave breve check vec overrightarrow "
    "overleftarrow overleftrightarrow overrightharpoon overleftharpoon underrightarrow overbrace underbrace overset "
    "underset stackrel boxed fbox cancel bcancel xcancel sout not".split()
)
"""Commands that print nothing of their own that a text layer would hold; what stands in their braces is printed.

Lines and arrows drawn over or through letters are drawings in a PDF, not text."""

SETTINGS = {"color": 1, "textcolor": 1, "colorbox": 1, "hspace": 1, "hspace*": 1, "kern": 0}
"""Commands whose first arguments (this many) are settings, not print."""

PRINTED = {**GREEK, **SYMBOLS}


def is_known(name: str) -> bool:
    """``name`` without its backslash."""
    return name in PRINTED or name in FUNCTIONS or name in STRUCTURE or name in SETTINGS or name in ("sqrt", "begin", "end")
