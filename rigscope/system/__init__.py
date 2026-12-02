"""Adapters to the operating system.

This package is the only code that starts processes, sends signals, makes
HTTP requests to model servers or reads /proc and /sys. Everything above it
(presets, power, services, the collector, the web layer) receives these
adapters as arguments, so tests can substitute fakes.
"""
