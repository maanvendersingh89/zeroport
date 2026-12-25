# Dashboard visual refresh

This is a source-code UI refresh of the native Tkinter desktop dashboard in app.py. It keeps the existing service, domain and CLI callbacks and the existing responsive layout. The refresh uses a deeper navy palette, higher-contrast text, blue primary actions, more generous card spacing, clearer section labels, and a wider initial window. The HTML file is unchanged; it is not the desktop entry point.

## Run
Use the existing platform launcher, or run `python3 app.py` (Windows: `python app.py`) from the project folder with Python and Tkinter installed. The existing startup behavior can automatically install missing tools; review the project and run only if you intend to do so.

## Validation
Python syntax compilation, CLI help, and the existing two port tests passed in a Linux environment. The graphical interface was not visually tested on Windows or macOS. No signed installers or new dependency compatibility guarantees are included. Existing backend behavior and limitations remain.
