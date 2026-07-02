"""Ponytail — Senior-lazy generation constraints.

Post-generation validator that constrains agent output to act like
the laziest senior dev: use existing tools, stdlib, and platform
features first; emit new abstractions or dependencies only when
absolutely necessary.

Usage:
    from ponytail.validator import PonytailValidator
    pv = PonytailValidator()
    violations = pv.validate(diff_text, repo_context)
    diff = pv.auto_fix(diff, violations)
"""
