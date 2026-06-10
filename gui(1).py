import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from tkinter.scrolledtext import ScrolledText
import json
from pathlib import Path
import pandas as pd
import logging
import subprocess
import sys
from datetime import datetime
from npm_processor import NPMProcessor
from qb_processor import QBProcessor
from batch_processor import BatchProcessor
from config_manager import ConfigManager


# --- Main GUI Class (Entire Window) ---
class GUIInterface(tk.Tk):
    """This is the TKinter GUI created to make operating this File Processor
    easy. Includes simplified QB & NPM mode selection. Also has a JSON config
    file selector, ideally in a drop down. Incorporates simple input & output
    path selection, and tools menu (for power users) & help menu.
    """

    def __init__(self):
        super().__init__()
        self.title("COBRA Processor v1.0")    # Set Window Name
        self.geometry("750x750")    # Set Main Window Size
        self.current_config = None    # Gives a place to store config data
        logging.basicConfig(level=logging.INFO,
                            format='%(asctime)s - %(levelname)s - %(message)s')
        self.config_manager = ConfigManager()
        self.create_widgets()    # Calls method to create other widgets
        self.load_config

    def create_widgets(self):
        # Create menu bar
        self.menu_bar = MenuBar(self, app_instance=self)
        # Mode selection Layout
        self.mode_frame = ModeSelectionFrame(
            self, app_instance=self)    # Fresh change
        self.mode_frame.pack(pady=10, padx=20)
        # File Type Layout
        self.file_type_frame = FileTypeFrame(self, app_instance=self)
        self.file_type_frame.pack(pady=10, padx=20)
        # Group Selection Layout
        self.group_select = GroupSelectionFrame(self, app_instance=self)
        self.group_select.pack(pady=10, padx=20)
        # JSON Selection Layout (for manual mode)
        self.json_select = JSONSelectionFrame(self, app_instance=self)
        # Guided File Selection Layout
        self.guided_file_select = GuidedFileSelectionFrame(
            self, app_instance=self)
        # File Selection Layout
        self.file_select = FileSelectionFrame(self, app_instance=self)
        self.file_select.pack(pady=10, padx=20)
        # Preview Frame Layout
        self.preview_frame = PreviewFrame(self)
        self.preview_frame.pack(pady=10, padx=20)
        # Create Process Button
        self.process_button = tk.Button(
            self, text="Process File", command=self.process_file, bg="blue", fg="white", font=("Arial", 14))
        self.process_button.pack(pady=20)
        # Status Bar - Stick to bottom of window
        self.status_bar = StatusBar(self)
        self.status_bar.pack(side='bottom', fill='x')
        # Calls load configuration last. loads the default config settings.
        self.load_config()

    def exit_application(self):
        """Closes the application when Exit selected from File Menu."""
        print("Closing Application...")
        self.destroy()

    def switch_to_cli(self):
        """
        Closes the GUI and opens a system terminal window pre-loaded
        with the command to run the CLI help
        """
        if not messagebox.askyesno("Switch to CLI Mode",
                                   "This will close the current window and open a command prompt/terminal.\n\n Do you want to proceed?"):
            return

        # Determine where we are
        current_dir = Path.cwd()
        script_name = "Main.py"
        # Use the current python interpreter to avoid path issues
        python_exe = sys.executable

        # Construct the command to open a new window
        # We run --help so the user immediately sees CLI options
        # instead of the GUI just popping back up (since Main.py defaults to GUI w/o args)

        try:
            # 'start' opens a new window
            # 'cmd /k' keeps the window open after the command runs so they can type more commands
            cmd = f'start cmd /k "{python_exe} {script_name} --help"'
            subprocess.Popen(cmd, shell=True, cwd=current_dir)

            # Close the GUI
            self.destroy()

        except Exception as e:
            messagebox.showerror(
                "Launch Error", f"Could not open terminal: {e}")

    def open_batch_window(self):
        """Launches the Batch Processing Pop-up Window."""
        # Check if config is valid first
        if not self.current_config:
            messagebox.showerror(
                "Error", "Please select a Group and File Type on the main screen first.")
            return

        # Pass the current config and settings to the new window
        BatchProcessWindow(self, self.current_config)

    def load_config(self):
        """Loads a JSON config file based on UI selections"""
        try:
            file_type = self.file_type_frame.file_type_var.get()
            group = self.group_select.group_var.get()

            # Use the manager to load
            self.current_config = self.config_manager.load_config_by_name(
                group, file_type)

            # Give user feedback
            config_name = self.current_config.get(
                'name', f"{group}_{file_type}")
            self.status_bar.set_status(f"Loaded config: {config_name}")
            print(self.current_config)

        except FileNotFoundError:
            self.status_bar.set_status(
                f"Error: Config file not found for {group}/{file_type}")
            self.current_config = None
        except Exception as e:
            print(f"An error occurred: {e}")
            self.status_bar.set_status(f"Error: {str(e)}")
            self.current_config = None

    def load_specific_config(self, filepath):
        """Loads a specific JSON config file chosen by the user."""
        try:
            # Use the manager
            self.current_config = self.config_manager.load_config_by_path(
                filepath)

            # User feedback
            self.status_bar.set_status(f"Loaded config: {Path(filepath).name}")
            print(self.current_config)

        except Exception as e:
            print(f"An error occurred: {e}")
            self.status_bar.set_status(f"Error loading config: {e}")
            self.current_config = None

    def process_file(self):
        """
        Main processing function called by the 'Process File' button.
        """
        logging.info("Process file button clicked.")
        self.status_bar.set_status("Currently Processing File...")
        self.update()    # Forces GUI to refresh & show status update.

        try:
            # 1. Validate Inputs
            if not self.validate_inputs():
                logging.warning("Processing halted due to invalid inputs.")
                return    # Stops execution if validation fails.

            # 2 Get validated selections
            file_type = self.file_type_frame.file_type_var.get()
            input_path = Path(self.file_select.input_entry.get())
            output_path = Path(self.file_select.output_entry.get())

            # 3. Select and create the correct processor instance
            logging.info(f"Selected file type: {file_type}")
            processor = None    # Initialize the variable

            if file_type == "NPM":
                logging.info("Creating NPMProcessor instance.")
                processor = NPMProcessor(self.current_config)

            elif file_type == "QB":
                logging.info("Creating QBProcessor instance.")
                processor = QBProcessor(self.current_config)

            else:
                # Safety check in case seomthing goes wrong
                logging.error(f"Unknown file type: {file_type}")
                messagebox.showerror(
                    "Error", f"Unknown file type '{file_type}' selected.")
                self.status_bar.set_status("Error: Unknown file type.")
                return
            #    (Assuming your processor class takes the config in its __init__)

            # 5. Call processor's main method
            #    (Assuming its method is called 'run' or 'process')
            logging.info(f"Starting {file_type} processor for {input_path}...")
            result_message = processor.run(input_path, output_path)

            # 6. Update status bar
            self.status_bar.set_status("File processing complete! :)")
            logging.info("Processing succesful!")

            # 7. Show success messagebox
            messagebox.showinfo(
                "Success", f"File processed successfully!\n\n{result_message}")

        except Exception as e:
            # Handle any unexpected errors from the processor
            logging.error(f"Processing failed: {e}", exc_info=True)
            self.status_bar.set_status(f"Processing Failed: {e}")
            messagebox.showerror("Processing Failed :()",
                                 f"An unexpected error occurred:\n{e}")
        pass

    def find_newest_file(self, directory):
        """Scans a directory and returns the path of the newest CSV file."""
        try:
            search_dir = Path(directory)
            # Check if directory exists
            if not search_dir.is_dir():
                logging.warning(f"Auto-find directory not found: {directory}")
                return None

            # Find all CSV and Excel files in that directory
            input_files = (list(search_dir.glob("*.csv")) +
                           list(search_dir.glob("*.xlsx")) +
                           list(search_dir.glob("*.xls")))
            if not input_files:
                logging.info(f"No input files found in {directory}")
                return None

            # Use max() to find the file with the newest modification time
            newest_file = max(input_files, key=lambda f: f.stat().st_mtime)
            logging.info(f"Found newest file: {newest_file}")
            return newest_file

        except Exception as e:
            logging.error(f"Error finding newest file: {e}", exc_info=True)
            return None

    def run_fully_automated(self):
        """Finds the newest file and populates the UI fields."""
        logging.info("Running Fully Automated mode...")
        self.status_bar.set_status("Finding newest file...")

        # Check if a config is loaded
        if not self.current_config:
            self.status_bar.set_status(
                "Error: No config loaded for auto-mode.")
            return

        # Get the input directory from the loaded config
        group = self.group_select.group_var.get()
        file_type = self.file_type_frame.file_type_var.get()

        if not group or not file_type:
            self.status_bar.set_status(
                "Error: Group or File Type not selected.")
            return

        input_dir = Path("Input_files") / group / file_type
        logging.info(f"Scanning for newest file in: {input_dir}")

        # Call your new scanner method
        newest_file = self.find_newest_file(input_dir)
        if newest_file:
            filepath_str = str(newest_file)
            # Populate the (hidden) input entry
            self.file_select.input_entry.delete(0, tk.END)
            self.file_select.input_entry.insert(0, filepath_str)

            # 1. Define the output directory
            output_dir = Path("Output_files") / group / file_type

            # 2. Create the directory if it doesn't exist (CRITICAL)
            output_dir.mkdir(parents=True, exist_ok=True)

            # 3. Create the new output filename
            input_stem = newest_file.stem    # E.g., my_data from my_data.csv
            output_filename = f"{input_stem}_processed.csv"
            output_path = output_dir / output_filename

            # 4. Populate the hidden output entry
            self.file_select.output_entry.delete(0, tk.END)
            self.file_select.output_entry.insert(0, str(output_path))
            # Update the preview frame
            self.preview_frame.update_preview(filepath_str)
            # Update the status bar
            self.status_bar.set_status(f"Found: {newest_file.name}")
        else:
            # If no file is found, clear everything
            self.file_select.input_entry.delete(0, tk.END)
            self.file_select.output_entry.delete(0, tk.END)
            self.preview_frame.update_preview(None)    # Clears preview
            self.status_bar.set_status(
                f"No new CSV files found in {input_dir}")

    def populate_guided_files(self):
        """Scans the directory and populates the GuidedFileSelectionFrame list."""
        logging.info("Populating guided file list...")
        self.status_bar.set_status("Scanning for files...")

        # 1. Get Selections
        group = self.group_select.group_var.get()
        file_type = self.file_type_frame.file_type_var.get()

        if not group or not file_type:
            self.status_bar.set_status(
                "Error: Group or File Type not selected.")
            self.guided_file_select.populate_file_list([])    # Clear list
            return
        # 2. Build and check directory path
        input_dir = Path("Input_files") / group / file_type

        if not input_dir.is_dir():
            logging.warning(f"Guided mode directory not found: {input_dir}")
            self.status_bar.set_status(
                f"Error: Directory not found for {group}/{file_type}")
            self.guided_file_select.populate_file_list([])    # Clear list
            return
        # 3. Scan for files
        input_files = (list(input_dir.glob("*.csv")) +
                       list(input_dir.glob("*.xlsx")) +
                       list(input_dir.glob("*.xls")))
        if not input_files:
            logging.info(f"No input files found in {input_dir}")
            self.status_bar.set_status(f"No input files found in {input_dir}")
            self.guided_file_select.populate_file_list([])    # Clear list
            return
        # 4. Get file metadata
        file_data = []
        for file_path in input_files:
            try:
                stat = file_path.stat()
                filename = file_path.name
                size_kb = round(stat.st_size / 1024, 1)
                mod_time_dt = datetime.fromtimestamp(stat.st_mtime)
                mod_time_str = mod_time_dt.strftime("%Y-%m-%d %H:%M:%S")
                # Store full_path as the 4th item (index 3)
                file_data.append(
                    (filename, mod_time_str, size_kb, str(file_path)))
            except Exception as e:
                logging.error(f"Error reading file stat for {file_path}: {e}")
        # 5. Sort by date modified (newest first)
        file_data.sort(key=lambda f: f[1], reverse=True)
        # 6. Populate the frame's list
        self.guided_file_select.populate_file_list(file_data)
        self.status_bar.set_status(f"Found {len(file_data)} files.")

    def on_guided_file_select(self, event):
        """Called when a user clicks a file in the guided selection list."""
        try:
            selected_item = self.guided_file_select.file_tree.selection()
            if not selected_item:
                return

            # Get the values from the selected item
            item_values = self.guided_file_select.file_tree.item(
                selected_item[0], 'values')

            filename = item_values[0]
            # Get the full path, which we stored as the 4th value (index 3)
            full_filepath = item_values[3]

            logging.info(f"Guided selection: {full_filepath}")

            # 1. Populate the hidden input entry
            self.file_select.input_entry.delete(0, tk.END)
            self.file_select.input_entry.insert(0, full_filepath)
            # 2. Update the preview
            self.preview_frame.update_preview(full_filepath)
            # 3. Auto-generate output path
            group = self.group_select.group_var.get()
            file_type = self.file_type_frame.file_type_var.get()
            output_dir = Path("Output_files") / group / file_type
            output_dir.mkdir(parents=True, exist_ok=True)

            input_stem = Path(full_filepath).stem
            output_filename = f"{input_stem}_processed.csv"
            output_path = output_dir / output_filename
            # 4. Populate the hidden output entry
            self.file_select.output_entry.delete(0, tk.END)
            self.file_select.output_entry.insert(0, str(output_path))

            self.status_bar.set_status(f"Selected: {filename}")

        except Exception as e:
            logging.error(
                f"Error in on_guided_file_select: {e}", exc_info=True)
            self.status_bar.set_status("Error: Could not select file.")

    def validate_inputs(self):
        """Checks all UI inputs before processing. Returns True if valid, False otherwise."""
        logging.info("Validating inputs...")
        mode = self.mode_frame.mode_var.get()
        # Check Config
        if not self.current_config:
            logging.warning("Validation failed: No config loaded.")
            messagebox.showerror(
                "Error", "No configuration is loaded. Please check selections.")
            self.status_bar.set_status("Error: No config loaded.")
            return False
        # Check Input File
        input_path_str = self.file_select.input_entry.get()
        if not input_path_str:
            if mode == "Fully Automated":
                logging.warning(
                    "Validation failed: No file found by automated scan.")
                messagebox.showerror(
                    "Error", "No input file found. Please run scan again")
                self.status_bar.set_status("Error: No auto-file found.")
            else:
                logging.warning("Validation failed: Input path is empty.")
                messagebox.showerror("Error", "Input file cannot be empty.")
                self.status_bar.set_status("Error: Input file empty.")
            return False
        input_path = Path(input_path_str)
        if not input_path.exists():
            logging.warning(
                f"Validation failed: Input file not found at {input_path}")
            messagebox.showerror(
                "Error", f"Input file not found:\n{input_path}")
            self.status_bar.set_status("Error: Input file not found.")
            return False
        # Check output Path
        output_path_str = self.file_select.output_entry.get()
        if not output_path_str:
            logging.warning("Validation failed: Output path is empty.")
            messagebox.showerror("Error", "Output path cannot be empty.")
            self.status_bar.set_status("Error: Output path empty.")
            return False

        output_dir = Path(output_path_str).parent
        if not output_dir.exists():
            logging.warning(
                f"Validation failed: Output directory does not exist: {output_dir}")
            messagebox.showerror(
                "Error", f"Output directory does not exist: \n{output_dir}")
            self.status_bar.set_status("Error: Output directory not found.")
            return False

        logging.info("Inputs validated successfully.")
        return True

    def run(self):
        """Start the GUI event loop"""
        self.mainloop()


class MenuBar:
    def __init__(self, root, app_instance):
        self.app = app_instance    # Handles functional relation w/GUI
        self.menubar = tk.Menu(root)
        self.create_menus()    # Calls create_menus builder
        root.config(menu=self.menubar)   # installs MenuBar to GUI

    def create_menus(self):
        # File Menu on Menu Bar
        file_menu = tk.Menu(self.menubar, tearoff=0)
        self.menubar.add_cascade(label="File", menu=file_menu)
        file_menu.add_command(label="Exit", command=self.app.exit_application)
        # Tools Menu on Menu Bar
        tools_menu = tk.Menu(self.menubar, tearoff=0)
        self.menubar.add_cascade(label="Tools", menu=tools_menu)
        tools_menu.add_command(label="CLI Mode",
                               command=self.app.switch_to_cli)
        tools_menu.add_command(label="Batch Processing Mode",
                               command=self.app.open_batch_window)
        tools_menu.add_command(label="Validation Mode", command=None)
        # Help Menu on Menu Bar
        help_menu = tk.Menu(self.menubar, tearoff=0)
        self.menubar.add_cascade(label="Help", menu=help_menu)
        help_menu.add_command(label="Coming Soon", command=None)


# --- Creating the Processing Mode Selection ---
class ModeSelectionFrame(tk.Frame):
    def __init__(self, parent, app_instance):
        super().__init__(parent)    # Builds chassis from tk.Frame
        self.app = app_instance
        self.create_widgets()    # Calls method below to add parts to chassis

    def create_widgets(self):
        # Mode label
        self.mode_label = tk.Label(self, text="Processing Mode:")
        # Label Formatting
        self.mode_label.grid(row=0, column=0)
        # Stores selected mode
        self.mode_var = tk.StringVar(value="Semi-Manual")
        # Drop down Menu & Formatting
        self.mode_dropdown = ttk.Combobox(self, textvariable=self.mode_var)
        self.mode_dropdown['values'] = ["Fully Automated",
                                        "Guided Selection", "Semi-Manual", "Fully-Manual"]
        # Where the options are mentioned
        self.mode_dropdown.grid(row=0, column=1)
        self.mode_dropdown.bind("<<ComboboxSelected>>", self.on_mode_change)
        pass

    def on_mode_change(self, event=None):
        """Called when user changes the mode in the dropdown."""

        # Get newly selected value
        selected_mode = self.mode_var.get()
        print(f"Mode changed to: {selected_mode}")    # Included for Debugging

        # Pulls the anchor widget that comes after the frames
        anchor_widget = self.app.preview_frame

        # --- Hide all conditional frames for a clean slate ---
        self.app.file_type_frame.pack_forget()
        self.app.group_select.pack_forget()
        self.app.file_select.pack_forget()
        self.app.json_select.pack_forget()
        self.app.guided_file_select.pack_forget()

        # Access other frames using self.app as phone line.
        # --- Assume file frame is called self.app.file_select
        # --- Assume group frame is self.app.group_select, etc.
        # Logic implementation
        if selected_mode == "Fully Automated":
            # Show file type and group, HIDE file select
            print("Showing file type/group selectors")
            self.app.file_type_frame.pack(
                pady=10, padx=20, before=anchor_widget)
            self.app.group_select.pack(
                pady=10, padx=20, before=anchor_widget)
            # Run the logic that auto-finds the file.
            self.app.run_fully_automated()

        elif selected_mode == "Guided Selection":
            # Show file type and group, HIDE file select
            print("Showing file type/group/guided selectors")
            self.app.file_type_frame.pack(
                pady=10, padx=20, before=anchor_widget)
            self.app.group_select.pack(
                pady=10, padx=20, before=anchor_widget)
            self.app.guided_file_select.pack(
                pady=10, padx=20, fill='x', before=anchor_widget)
            self.app.populate_guided_files()

        elif selected_mode == "Semi-Manual":
            # Show all three original frames
            print("Showing file/group/type selectors")
            self.app.file_type_frame.pack(
                pady=10, padx=20, before=anchor_widget)
            self.app.group_select.pack(
                pady=10, padx=20, before=anchor_widget)
            self.app.file_select.pack(
                pady=10, padx=20, before=anchor_widget)

        elif selected_mode == "Fully-Manual":
            # Hide file type/group, show JSON select and file select
            print("Showing JSON/file selectors")
            self.app.json_select.pack(
                pady=10, padx=20, before=anchor_widget)
            self.app.file_select.pack(
                pady=10, padx=20, before=anchor_widget)
            # Seems this stores the state of the previous selection rather than being a real choice
        # The event=None is important. the .bind() will pass an event object
        # that we don't need, but the fx must be able to accept it.


# --- Create File Type Selection Frame (NPM/QB) ---
class FileTypeFrame(tk.Frame):
    def __init__(self, parent, app_instance):
        super().__init__(parent)
        self.app = app_instance
        self.create_widgets()

    def create_widgets(self):
        # Objects Created
        self.file_type_var = tk.StringVar(value="NPM")    # stores default
        self.label = tk.Label(self, text="File Type:")

        # Creating Buttons
        self.npm_radio = tk.Radiobutton(
            self, text="NPM", variable=self.file_type_var, value="NPM", command=self.on_file_type_change)
        self.qb_radio = tk.Radiobutton(
            self, text="QB", variable=self.file_type_var, value="QB", command=self.on_file_type_change)
        # Widget Grid Arrangement
        self.label.grid(row=0, column=0, rowspan=2)
        self.npm_radio.grid(row=0, column=1, sticky="w")
        self.qb_radio.grid(row=1, column=1, sticky="w")

    def on_file_type_change(self):
        """
        Called when a radio button is clicked.
        Loads config and re-runs auto-scan if in automated mode.
        """
        # 1. Load the config for the new selection
        self.app.load_config()

        # 2. If in auto-mode, re run the file scan
        current_mode = self.app.mode_frame.mode_var.get()
        if current_mode == "Fully Automated":
            logging.info("File type changed, re-running auto scan.")
            self.app.run_fully_automated()
        elif current_mode == "Guided Selection":
            logging.info("File type changed, re-populating guided list.")
            self.app.populate_guided_files()


# --- Create Group Selection Frame ---
class GroupSelectionFrame(tk.Frame):
    def __init__(self, parent, app_instance):
        super().__init__(parent)
        self.app = app_instance
        self.create_widgets()

    def create_widgets(self):
        # Selection layout
        self.group_label = tk.Label(self, text="Group:")
        self.group_var = tk.StringVar(value="Canton City Schools (Stark)")
        self.group_dropdown = ttk.Combobox(
            self, textvariable=self.group_var, width=30)
        self.group_dropdown['values'] = ["Canton City Schools (Stark)", "Stow City Schools (Stark)", "Summit Board DD (Stark)",
                                         "Marion City Schools (Stark)", "Trumbull Board DD (Stark)", "Akron Public Schools", "Toledo Public Schools", "Cleveland Guardians"]
        # Drop down layout
        self.group_label.grid(row=0, column=0, sticky="w")
        self.group_dropdown.grid(row=0, column=1, sticky="w")
        self.group_dropdown.bind("<<ComboboxSelected>>", self.on_group_change)

    def on_group_change(self, event=None):
        """
        Tells the main app to reload the config.
        re-runs auto-scan if in automated mode.
        """
        # 1. Load the config for the new selection
        self.app.load_config()

        # 2. If in auto-mode re-run the file scan
        current_mode = self.app.mode_frame.mode_var.get()
        if current_mode == "Fully Automated":
            logging.info("Group changed, re-running auto scan.")
            self.app.run_fully_automated()
        elif current_mode == "Guided Selection":
            logging.info("Group changed, re-populating guided list.")
            self.app.populate_guided_files()


# --- Create JSON Selection Frame ---
class JSONSelectionFrame(tk.Frame):
    def __init__(self, parent, app_instance):
        super().__init__(parent)
        self.app = app_instance
        self.create_widgets()

    def create_widgets(self):
        # Input BUtton Appearance and Function
        self.json_label = tk.Label(self, text="JSON Config File:")
        self.json_entry = tk.Entry(self, width=40)
        self.json_button = tk.Button(
            self, text="Browse", command=self.browse_json_file)

        # Input Button Structure
        self.json_label.grid(row=0, column=0, sticky="w")
        self.json_entry.grid(row=0, column=1, sticky="ew")
        self.json_button.grid(row=0, column=2, sticky="w")

    def browse_json_file(self):
        """Opens a file dialog to select a JSON config file."""
        filepath = filedialog.askopenfilename(
            filetypes=[("JSON files", "*.json"), ("All files", "*.*")]
        )
        if not filepath:    # If the user hits Cancel
            return
        self.json_entry.delete(0, tk.END)
        self.json_entry.insert(0, filepath)
        self.app.load_specific_config(filepath)


# --- Create Guided File Selection Frame ---
class GuidedFileSelectionFrame(tk.Frame):
    def __init__(self, parent, app_instance):
        super().__init__(parent)
        self.app = app_instance
        self.create_widgets()

    def create_widgets(self):
        # --- Label and Refresh Button ---
        self.label = tk.Label(self, text="Select Input File:")
        self.refresh_button = tk.Button(
            self, text="Refresh List", command=self.app.populate_guided_files)

        self.label.grid(row=0, column=0, sticky="w", pady=(0, 5))
        self.refresh_button.grid(row=0, column=1, sticky="e", pady=(0, 5))

        # --- Treeview for file list ---
        tree_frame = tk.Frame(self)
        self.file_tree = ttk.Treeview(
            tree_frame, show='headings', height=5, selectmode='browse')

        # Define columns
        self.file_tree['columns'] = ("filename", "date", "size", "full_path")

        # Format columns
        self.file_tree.heading("filename", text="File Name", anchor='w')
        self.file_tree.heading("date", text="Date Modified", anchor='w')
        self.file_tree.heading("size", text="Size (KB)", anchor='w')
        self.file_tree.heading("full_path", text="Full Path", anchor='w')

        self.file_tree.column("filename", anchor='w', width=250)
        self.file_tree.column("date", anchor='w', width=150)
        self.file_tree.column("size", anchor='w', width=80)
        # --- Hide the full_path column from the user ---
        self.file_tree.column("full_path", width=0, stretch=tk.NO, anchor='w')

        # --- Scrollbar ---
        self.yscrollbar = ttk.Scrollbar(
            tree_frame, orient='vertical', command=self.file_tree.yview)
        self.file_tree.configure(yscrollcommand=self.yscrollbar.set)

        # --- Grid layout ---
        tree_frame.grid(row=1, column=0, columnspan=2, sticky="nsew")
        self.file_tree.grid(row=0, column=0, sticky="nsew")
        self.yscrollbar.grid(row=0, column=1, sticky="ns")

        # --- Bind selection event ---
        self.file_tree.bind("<<TreeviewSelect>>",
                            self.app.on_guided_file_select)

        # --- Configure resizing ---
        self.grid_columnconfigure(0, weight=1)
        tree_frame.grid_columnconfigure(0, weight=1)
        tree_frame.grid_rowconfigure(0, weight=1)

    def populate_file_list(self, file_data):
        """Clears the list and populates it with new file data."""
        # Clear old data
        self.file_tree.delete(*self.file_tree.get_children())
        # Inset new data
        for item in file_data:
            # item = (filename, mod_time_str, size_kb, full_path)
            # We only show the first 3 items
            self.file_tree.insert(
                '', 'end', values=item)


# --- Create File Selection Frame ---
class FileSelectionFrame(tk.Frame):
    def __init__(self, parent, app_instance):
        super().__init__(parent)
        self.app = app_instance
        self.create_widgets()

    def create_widgets(self):
        # Input Button Appearance and Function
        self.input_label = tk.Label(self, text="Input File:")
        self.input_entry = tk.Entry(self, width=50)
        self.input_button = tk.Button(
            self, text="Browse", command=self.browse_input_file)
        # Output Button Appearance and Function
        self.output_label = tk.Label(self, text="Output File:")
        self.output_entry = tk.Entry(self, width=50)
        self.output_button = tk.Button(
            self, text="Browse", command=self.browse_output_file)
        # Input Button Structure
        self.input_label.grid(row=0, column=0, sticky="w")
        self.input_entry.grid(row=0, column=1, sticky="ew")
        self.input_button.grid(row=0, column=2, sticky="w")
        # Output Button Structure
        self.output_label.grid(row=1, column=0, sticky="w")
        self.output_entry.grid(row=1, column=1, sticky="ew")
        self.output_button.grid(row=1, column=2, sticky="w")

    def browse_input_file(self):
        """Opens a file dialog to select an input file."""
        filepath = filedialog.askopenfilename(
            filetypes=[("All supported files", "*.csv *.xlsx *.xls"),
                       ("CSV files", "*.csv"),
                       ("Excel files", "*.xlsx *.xls"),
                       ("All files", "*.*")]
        )
        if not filepath:    # If the user hits"Cancel", filepath will be empty
            return
        # Clear the entry from pos 0 to end
        self.input_entry.delete(0, tk.END)
        self.input_entry.insert(0, filepath)    # Insert new filepath at pos 0
        # Use the phone line to call the preview frame
        self.app.preview_frame.update_preview(filepath)

    def browse_output_file(self):
        """Opens a save file dialog to select an output file."""
        filepath = filedialog.asksaveasfilename(
            defaultextension=".csv",
            filetypes=[("CSV files", "*.csv"), ("All files", "*.*")]
        )
        if not filepath:    # If the user hits "Cancel"
            return
        self.output_entry.delete(0, tk.END)    # Clear the entry
        self.output_entry.insert(0, filepath)    # Insert new filepath


# --- Create Preview Frame ---
class PreviewFrame(tk.Frame):
    def __init__(self, parent):
        super().__init__(parent)
        self.create_widgets()

    def create_widgets(self):
        # Objects created
        self.preview_label = tk.Label(self, text="Preview:")
        # --- Frame to hold Treeview and Scrollbars ---
        tree_frame = tk.Frame(self)

        # Treeview Widget
        self.preview_tree = ttk.Treeview(tree_frame, show='headings', height=7)

        # Scrollbars
        self.yscrollbar = ttk.Scrollbar(
            tree_frame, orient='vertical', command=self.preview_tree.yview)
        self.xscrollbar = ttk.Scrollbar(
            tree_frame, orient='horizontal', command=self.preview_tree.xview)

        # Configure the treeview to use the scrollbars
        self.preview_tree.configure(
            yscrollcommand=self.yscrollbar.set,
            xscrollcommand=self.xscrollbar.set
        )

        # Object layout
        self.preview_label.grid(row=0, column=0, sticky="w")
        tree_frame.grid(row=1, column=0, sticky="nsew")

        # Treeview and Scrollbars layout
        self.preview_tree.grid(row=0, column=0, sticky="nsew")
        self.yscrollbar.grid(row=0, column=1, sticky="ns")
        self.xscrollbar.grid(row=1, column=0, sticky="ew")

        # Grid Resizing
        self.grid_rowconfigure(1, weight=1)
        self.grid_columnconfigure(0, weight=1)
        tree_frame.grid_rowconfigure(0, weight=1)
        tree_frame.grid_columnconfigure(0, weight=1)

    def update_preview(self, filepath):
        """Loads the first 5 rows of a file & displays them in Treeview"""

        # Clear the old data
        self.preview_tree.delete(
            *self.preview_tree.get_children())    # Clear Rows
        self.preview_tree['columns'] = ()    # Clear columns

        if not filepath:
            return    # Do nothing if the filepath is empty
        try:
            # 1. Read the file using pandas
            suffix = Path(filepath).suffix.lower()
            if suffix in ('.xlsx', '.xls'):
                df = pd.read_excel(filepath, nrows=5)
            else:
                df = pd.read_csv(filepath, nrows=5)
            # 2. Set up Treeview columns
            columns = list(df.columns)
            self.preview_tree['columns'] = columns

            for col in columns:
                self.preview_tree.heading(col, text=col)
                self.preview_tree.column(
                    col, width=100, anchor='w')    # default width

            # 3. Populate treeview rows
            for index, row in df.iterrows():
                self.preview_tree.insert('', 'end', values=list(row))

        except Exception as e:
            # show a simple error if the file can't be read
            error_message = f"Error reading file:\n{e}"
            # Show error in the treeview
            self.preview_tree['columns'] = ("Error")
            self.preview_tree.heading("Error", text="Error")
            self.preview_tree.column("Error", anchor='w')
            self.preview_tree.insert('', 'end', values=(error_message,))


# --- Create Status Bar ---
class StatusBar(tk.Frame):
    def __init__(self, parent):
        super().__init__(parent)
        self.create_widgets()

    def create_widgets(self):
        self.status_label = tk.Label(
            self, text="Status: Ready to Process", anchor='w')
        self.status_label.pack(side='left', fill='x', padx=5)

    def set_status(self, message):
        """Updates the text of the status label"""
        self.status_label.config(text=f"Status: {message}")


def launch_gui():
    """Entry point for GUI"""
    app = GUIInterface()
    app.run()

# --- Create Batch Processing Window ---


class BatchProcessWindow(tk.Toplevel):
    """
    A popup window for handling batch processing of multiple CSV files.
    It inherits the current configuration (Group/Type) from the main window.
    """

    def __init__(self, parent, config):
        super().__init__(parent)
        self.title("Batch Processing Mode")
        self.geometry("600x500")
        self.config = config
        self.parent = parent

        self.create_widgets()

    def create_widgets(self):
        # Header
        config_name = self.config.get('name', 'Unknown Config')
        header = tk.Label(self, text=f"Batch Processing using config: {config_name}",
                          font=("Arial", 10, "bold"), pady=10)
        header.pack()

        # Frames for folder selection
        src_frame = tk.Frame(self)
        src_frame.pack(fill='x', padx=20, pady=5)

        tk.Label(src_frame, text="Source Folder:").pack(side='left')
        self.src_entry = tk.Entry(src_frame, width=40)
        self.src_entry.pack(side='left', padx=5)
        tk.Button(src_frame, text="Browse",
                  command=self.browse_src).pack(side='left')

        dest_frame = tk.Frame(self)
        dest_frame.pack(fill='x', padx=20, pady=5)

        tk.Label(dest_frame, text="Output Folder:").pack(side='left')
        self.dest_entry = tk.Entry(dest_frame, width=40)
        self.dest_entry.pack(side='left', padx=5)
        tk.Button(dest_frame, text="Browse",
                  command=self.browse_dest).pack(side='left')

        # Process Button
        tk.Button(self, text="RUN BATCH PROCESS", command=self.run_batch,
                  bg="green", fg="white", font=("Arial", 12, "bold")).pack(pady=15)

        # Log Area
        tk.Label(self, text="Processing Logic:").pack(anchor='w', padx=20)
        self.log_area = ScrolledText(self, height=15)
        self.log_area.pack(fill='both', expand=True, padx=20, pady=(0, 20))

    def browse_src(self):
        path = filedialog.askdirectory()
        if path:
            self.src_entry.delete(0, tk.END)
            self.src_entry.insert(0, path)

    def browse_dest(self):
        path = filedialog.askdirectory()
        if path:
            self.dest_entry.delete(0, tk.END)
            self.dest_entry.insert(0, path)

    def log(self, message):
        self.log_area.insert(tk.END, message + "\n")
        self.log_area.see(tk.END)
        self.update()    # Force UI refresh

    def run_batch(self):
        src_path = self.src_entry.get()
        dest_path = self.dest_entry.get()

        if not src_path or not dest_path:
            messagebox.showerror(
                "Error", "Please select both Source and Output folders.")
            return

        src_dir = Path(src_path)
        dest_dir = Path(dest_path)

        # Get the file type from the parent window to pass to the processor
        file_type = self.parent.file_type_frame.file_type_var.get()

        # Initialize the BatchProcessor from logic layer
        batch_runner = BatchProcessor(self.config, file_type)

        # Iterate over the generator to update the GUI log in real-time
        # The GUI now just listens to the logic layer, it doesn't do the work.
        for message in batch_runner.process_folder(src_dir, dest_dir):
            self.log(message)

        # Show final summary
        stats = batch_runner.stats
        messagebox.showinfo("Batch Complete",
                            f"Processed {stats['total']} files.\n"
                            f"Success: {stats['success']}\n"
                            f"Failed: {stats['failed']}")
