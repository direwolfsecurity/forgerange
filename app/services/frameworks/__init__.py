"""MITRE catalogs: fetch or upload, parse, compare with what is loaded, apply.

Each catalog has a module with fetch() and parse(). parse() turns the raw
files into a Catalog of plain Items and Links; sync.py does the database
side. See SOURCES in sources.py for the list.
"""
