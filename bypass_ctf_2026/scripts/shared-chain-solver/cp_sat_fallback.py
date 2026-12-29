"""A z3-backed stand-in for the small part of ortools.sat.python.cp_model these solvers use.

chain_runner.py installs it only when ortools is missing. Real ortools is faster.
"""
import sys, types
import z3


def _lit(x):
    return x if isinstance(x, bool) or z3.is_bool(x) else x == 1


class _Constraint:
    def __init__(self, model, expr):
        self.model, self.expr, self.given = model, expr, []
        model.constraints.append(self)

    def OnlyEnforceIf(self, *given):
        for g in given:
            self.given += list(g) if isinstance(g, (list, tuple)) else [g]
        return self

    def build(self):
        return z3.Implies(z3.And([_lit(g) for g in self.given]), self.expr) if self.given else self.expr


class CpModel:
    def __init__(self):
        self.constraints, self.variables, self.objective = [], [], None

    def NewIntVar(self, lo, hi, name):
        v = z3.Int(f"v{id(self)}_{len(self.variables)}")
        self.variables.append(v)
        self.Add(z3.And(v >= lo, v <= hi))
        return v

    def NewBoolVar(self, name):
        v = self.NewIntVar(0, 1, name)
        v.Not = lambda: v == 0
        return v

    def Add(self, expr):
        return _Constraint(self, z3.BoolVal(expr) if isinstance(expr, bool) else expr)

    def AddAllDifferent(self, xs):
        return self.Add(z3.Distinct(list(xs)))

    def AddExactlyOne(self, xs):
        return self.Add(z3.PbEq([(_lit(x), 1) for x in xs], 1))

    def AddBoolOr(self, xs):
        return self.Add(z3.Or([_lit(x) for x in xs]))

    def Minimize(self, e):
        self.objective = ("minimize", e)

    def Maximize(self, e):
        self.objective = ("maximize", e)


OPTIMAL, FEASIBLE, INFEASIBLE, UNKNOWN = 4, 2, 3, 0


class CpSolverSolutionCallback:
    def Value(self, x):
        return self._solver.Value(x)


class CpSolver:
    def __init__(self):
        self.parameters = types.SimpleNamespace(enumerate_all_solutions=False)

    def Solve(self, model, callback=None):
        s = z3.Optimize() if model.objective else z3.Solver()
        s.add([c.build() for c in model.constraints])
        if model.objective:
            getattr(s, model.objective[0])(model.objective[1])
        found = False
        while s.check() == z3.sat:
            found, self.model = True, s.model()
            if callback:
                callback._solver = self
                callback.on_solution_callback()
            if not (callback and self.parameters.enumerate_all_solutions):
                break
            s.add(z3.Or([v != self.model.eval(v, True) for v in model.variables]))
        return OPTIMAL if found else INFEASIBLE

    def Value(self, x):
        return x if isinstance(x, int) else self.model.eval(x, True).as_long()

    def ObjectiveValue(self):
        return self.Value(self._objective)

    def StatusName(self, status):
        return {4: "OPTIMAL", 2: "FEASIBLE", 3: "INFEASIBLE"}.get(status, "UNKNOWN")


def install():
    cp_model = sys.modules[__name__]
    ortools, sat, python = (types.ModuleType(n) for n in ("ortools", "ortools.sat", "ortools.sat.python"))
    ortools.sat, sat.python, python.cp_model = sat, python, cp_model
    sys.modules.update({"ortools": ortools, "ortools.sat": sat, "ortools.sat.python": python,
                        "ortools.sat.python.cp_model": cp_model})
