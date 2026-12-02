import re

# --- 1. DATA STRUCTURES ---
class Term:
    def __init__(self, name, args=()):
        self.name, self.args = name, tuple(args)
        self.is_var = not self.args and name[0].islower()
    def __repr__(self): return f"{self.name}({', '.join(map(str, self.args))})" if self.args else self.name
    def __eq__(self, o): return isinstance(o, Term) and (self.name, self.args) == (o.name, o.args)
    def __hash__(self): return hash((self.name, self.args))

class Lit:
    def __init__(self, pred, args, neg=False):
        self.pred, self.args, self.neg = pred, tuple(args), neg
    def negate(self): return Lit(self.pred, self.args, not self.neg)
    def __repr__(self): return f"{'~' if self.neg else ''}{self.pred}({', '.join(map(str, self.args))})"
    def __eq__(self, o): return isinstance(o, Lit) and (self.pred, self.args, self.neg) == (o.pred, o.args, o.neg)
    def __hash__(self): return hash((self.pred, self.args, self.neg))

class Node:
    def __init__(self, lits, p1=None, p2=None, subst=None):
        self.lits, self.p1, self.p2, self.subst = lits, p1, p2, subst or {}
    def __repr__(self): return " V ".join(map(str, self.lits)) if self.lits else "{  }"

# --- 2. PARSER & CNF CONVERTER ---
def parse_term(s):
    s = s.strip()
    if '(' not in s: return Term(s)
    name, inner = s[:s.index('(')].strip(), s[s.index('(')+1 : s.rindex(')')]
    args, d, cur = [], 0, []
    for c in inner:
        d += (c == '(') - (c == ')')
        if c == ',' and d == 0: args.append("".join(cur)); cur = []
        else: cur.append(c)
    if cur: args.append("".join(cur))
    return Term(name, [parse_term(a) for a in args])

def parse_lit(s):
    s, neg = s.strip(), False
    while s.startswith(('~', '!', '¬')): neg, s = not neg, s[1:].strip()
    m = re.match(r'^(\w+)\((.*)\)$', s)
    if not m: raise ValueError(f"Invalid literal: {s}")
    args = [parse_term(a) for a in re.split(r',(?![^()]*\))', m.group(2))] if m.group(2).strip() else []
    return Lit(m.group(1), args, neg)

def to_cnf(stmt):
    stmt = re.sub(r'\b(forall|exists)\s+[a-z0-9_,\s]+\.?\s*', '', stmt.strip(), flags=re.I)
    if '->' in stmt or '=>' in stmt:
        lhs, rhs = re.split(r'->|=>', stmt)
        l_lits = [parse_lit(x).negate() for x in re.split(r'\^|&|\band\b', lhs) if x.strip()]
        return [l_lits + rc for rc in to_cnf(rhs)]
    return [[parse_lit(l) for l in re.split(r'\||\s+[vV]\s+|\bor\b', c) if l.strip()]
            for c in re.split(r'\^|&|\band\b', stmt) if c.strip()]

# --- 3. UNIFICATION & RESOLUTION ---
def occur(v, x, sub):
    if v == x: return True
    if x.is_var and x in sub: return occur(v, sub[x], sub)
    return any(occur(v, a, sub) for a in x.args)

def unify(x, y, sub):
    if sub is None or x == y: return sub
    if isinstance(x, Term) and x.is_var:
        return unify(sub[x], y, sub) if x in sub else (None if occur(x, y, sub) else {**sub, x: y})
    if isinstance(y, Term) and y.is_var:
        return unify(x, sub[y], sub) if y in sub else (None if occur(y, x, sub) else {**sub, y: x})
    if type(x) is type(y) and len(x.args) == len(y.args):
        if getattr(x, 'name', getattr(x, 'pred', None)) != getattr(y, 'name', getattr(y, 'pred', None)): return None
        for a, b in zip(x.args, y.args): sub = unify(a, b, sub)
        return sub
    return None

def apply_t(t, sub):
    if t.is_var and t in sub: return apply_t(sub[t], sub)
    return Term(t.name, [apply_t(a, sub) for a in t.args]) if t.args else t

def apply_l(l, sub): return Lit(l.pred, [apply_t(a, sub) for a in l.args], l.neg)

def std_vars(lits, c):
    ren = lambda t: Term(f"{t.name}_{c}") if t.is_var else (Term(t.name, [ren(a) for a in t.args]) if t.args else t)
    return [Lit(l.pred, [ren(a) for a in l.args], l.neg) for l in lits]

def resolve(ci, cj):
    res_list = []
    for li in ci:
        for lj in cj:
            if li.pred == lj.pred and li.neg != lj.neg and (sub := unify(li, lj, {})) is not None:
                res = list(dict.fromkeys([apply_l(l, sub) for l in ci if l != li] + [apply_l(l, sub) for l in cj if l != lj]))
                clean = lambda t: re.sub(r'_\d+$', '', str(t))
                c_sub = {clean(k): clean(apply_t(v, sub)) for k, v in sub.items() if clean(k) != clean(apply_t(v, sub))}
                res_list.append((res, c_sub))
    return res_list

def prove(kb, query):
    nodes = [Node(c) for c in kb]
    goal = Node([query.negate()])
    nodes.append(goal)
    seen, sos, cnt = {frozenset(n.lits) for n in nodes}, [goal], 1
    while sos:
        nxt = []
        for cur in sos:
            for p in nodes:
                if cur is p: continue
                for res, sub in resolve(std_vars(cur.lits, cnt), std_vars(p.lits, cnt + 1)):
                    cnt += 2
                    node = Node(res, cur, p, sub)
                    if not res: return node
                    if (k := frozenset(res)) not in seen:
                        seen.add(k); nxt.append(node); nodes.append(node)
        sos = nxt
    return None

# --- 4. SLIDE-STYLE TREE PRINTER ---
def print_tree(root, subproof=False):
    steps, subs, cur = [], [], root
    while cur and cur.p1 and cur.p2:
        if cur.p2.p1: subs.append(cur.p2)
        steps.append((cur.p1, cur.p2, cur.subst))
        cur = cur.p1
    for sp in subs: print_tree(sp, True)
    w = max((len(str(l)) for l, _, _ in steps), default=25) + 6
    print()
    for l, r, s in reversed(steps):
        s_str = "{" + ", ".join(f"{v}/{k}" for k, v in s.items()) + "}" if s else ""
        print(f"{str(l):<{w}}{r}\n   \\{' '*(w-10)}/      {s_str}\n    \\{' '*(w-12)}/")
    print(f"     {root}\n" if subproof else "     {  }  Hence proved.\n")

# --- 5. USER INPUT ---
if __name__ == "__main__":
    print("Enter KB statements (supports ->, ^, V, ~). Type 'DONE' when finished:")
    kb = []
    while (inp := input(f"Statement {len(kb)+1}: ").strip()).upper() != 'DONE':
        if inp:
            try: kb.extend(to_cnf(inp))
            except Exception as e: print(f"Error: {e}")
    while True:
        try: query = parse_lit(input("Enter Query: ")); break
        except Exception as e: print(f"Error: {e}")

    root = prove(kb, query)
    print_tree(root) if root else print("\nCannot be proved.")


print("DAKSHATHA M 1WA24CS102")
