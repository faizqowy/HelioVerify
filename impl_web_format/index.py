import os
import json
import tempfile
import shutil
from pathlib import Path
from flask import Flask, request, jsonify, abort, render_template
from werkzeug.utils import secure_filename

# -----------------------------------------------------------------
# 1. ADJUST PYTHON PATH TO FIND MODULES
# -----------------------------------------------------------------
import sys
# Get the absolute path of the directory containing this file (app.py)
# e.g., /path/to/project_root/src
current_file_dir = os.path.dirname(os.path.abspath(__file__))

# Get the parent directory (which is 'project_root')
# e.g., /path/to/project_root
project_root_dir = os.path.dirname(current_file_dir)

# Add the project_root directory to the beginning of the Python path
sys.path.insert(0, project_root_dir)

# -----------------------------------------------------------------
# 2. IMPORT YOUR HELIOVERIFY CLASSES
# -----------------------------------------------------------------
# Now you can import using the full path from 'project_root'
try:
    from tools.parser.routes_parser import RouteParser
    from tools.parser.main_parser import MainParser
    from tools.solver.main_solver import Z3MicroservicesSolver
except ImportError as e:
    print("="*50)
    print("CRITICAL ERROR: Could not import parser/solver classes.")
    print("Please make sure your directory structure matches the expected layout:")
    print(f"  {project_root_dir}/tools/parser/routes_parser.py")
    print(f"  {project_root_dir}/tools/parser/main_parser.py")
    print(f"  {project_root_dir}/tools/solver/main_solver.py")
    print(f"Details: {e}")
    print("="*50)
    exit(1)

# -----------------------------------------------------------------
# 2. FLASK APPLICATION SETUP
# -----------------------------------------------------------------
app = Flask(__name__)
# Set a reasonable upload limit (e.g., 16 MB)
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024

# -----------------------------------------------------------------
# 3. HELPER FUNCTIONS FOR FILE HANDLING
# -----------------------------------------------------------------

def save_files_to_temp(file_list, temp_dir):
    """Saves a list of FileStorage objects to a temp dir and returns their paths."""
    saved_paths = []
    for file_storage in file_list:
        if file_storage and file_storage.filename:
            filename = secure_filename(file_storage.filename)
            file_path = os.path.join(temp_dir, filename)
            file_storage.save(file_path)
            saved_paths.append(file_path)
    return saved_paths

# -----------------------------------------------------------------
# 4. API ENDPOINTS
# -----------------------------------------------------------------

@app.route('/')
def index():
    """Serve the main HTML application page."""
    return render_template('index.html')

@app.route('/api/parse-routes', methods=['POST'])
def handle_parse_routes():
    """
    Endpoint for parsing source code files.
    - Expects: 'source_files' (list of files) in form-data.
    - Returns: JSON output from RouteParser.
    """
    if 'source_files' not in request.files:
        return jsonify({"error": "Missing 'source_files' in form-data"}), 400
    
    files = request.files.getlist('source_files')
    if not files or all(f.filename == '' for f in files):
        return jsonify({"error": "No files selected for upload"}), 400

    # Create a temporary directory to store files
    temp_dir = tempfile.mkdtemp()
    
    try:
        saved_paths = save_files_to_temp(files, temp_dir)
        
        # Initialize and run the RouteParser
        parser = RouteParser()
        parsed_data = parser.parse_files(saved_paths)
        
        # Return the resulting JSON
        return jsonify(parsed_data)
        
    except Exception as e:
        return jsonify({"error": f"Failed to parse routes: {str(e)}"}), 500
    finally:
        # Clean up the temporary directory
        if os.path.exists(temp_dir):
            shutil.rmtree(temp_dir)

@app.route('/api/parse-specs', methods=['POST'])
def handle_parse_specs():
    """
    Endpoint for parsing system specification files.
    - Expects: 'compose_file' (one file) and 'openapi_files' (list of files).
    - Returns: JSON output from MainParser.
    """
    if 'compose_file' not in request.files:
        return jsonify({"error": "Missing 'compose_file' in form-data"}), 400
    if 'openapi_files' not in request.files:
        return jsonify({"error": "Missing 'openapi_files' in form-data"}), 400

    compose_file = request.files['compose_file']
    openapi_files = request.files.getlist('openapi_files')

    if not compose_file or compose_file.filename == '':
        return jsonify({"error": "No compose_file selected"}), 400
    if not openapi_files or all(f.filename == '' for f in openapi_files):
        return jsonify({"error": "No openapi_files selected"}), 400

    temp_dir = tempfile.mkdtemp()
    
    try:
        # Save compose file
        compose_path = save_files_to_temp([compose_file], temp_dir)[0]
        # Save openapi files
        openapi_paths = save_files_to_temp(openapi_files, temp_dir)

        # --- Replicate logic from MainParser.parse_to_json ---
        # This is better than making MainParser write a file,
        # just to read it back. We build the dict in memory.
        parser = MainParser()
        
        docker_services = parser.parse_docker_compose(compose_path)
        openapi_routes = parser.parse_multiple_openapi(openapi_paths)

        # Group routes by service
        services_dict = {}
        for route_name, route_info in openapi_routes.items():
            service_name = parser.infer_service_from_tags(route_info['tags'])
            if service_name not in services_dict:
                services_dict[service_name] = {"routes": {}}
            services_dict[service_name]["routes"][route_name] = {
                "method": route_info['method'],
                "path": route_info['path']
            }

        # Generate other sections
        communications = parser.generate_communications(docker_services)
        policies = parser.generate_policies(openapi_routes)
        properties = parser.generate_properties(communications)

        # Assemble final structure
        final_spec_dict = {
            "services": services_dict,
            "communications": communications,
            "policies": policies,
            "properties": properties
        }
        # --- End of MainParser logic ---

        return jsonify(final_spec_dict)
        
    except Exception as e:
        return jsonify({"error": f"Failed to parse specs: {str(e)}"}), 500
    finally:
        # Clean up the temporary directory
        if os.path.exists(temp_dir):
            shutil.rmtree(temp_dir)

@app.route('/api/verify', methods=['POST'])
def handle_verify():
    """
    Endpoint for running the Z3 solver and verification.
    - Expects: 'specs_file' (one JSON file) and 'routes_file' (one JSON file).
    - Returns: JSON verification report.
    """
    if 'specs_file' not in request.files:
        return jsonify({"error": "Missing 'specs_file' (JSON from /api/parse-specs)"}), 400
    if 'routes_file' not in request.files:
        return jsonify({"error": "Missing 'routes_file' (JSON from /api/parse-routes)"}), 400

    specs_file = request.files['specs_file']
    routes_file = request.files['routes_file']

    temp_dir = tempfile.mkdtemp()
    
    try:
        # Save the two required JSON files
        specs_path = save_files_to_temp([specs_file], temp_dir)[0]
        routes_path = save_files_to_temp([routes_file], temp_dir)[0]

        # Initialize and run the Z3MicroservicesSolver
        solver = Z3MicroservicesSolver()
        result = solver.verify(specs_path, routes_path) # This returns a VerificationResult dataclass

        # Convert the VerificationResult dataclass to a JSON-serializable dict
        # (This logic is from your main_solver.py's main function)
        result_dict = {
            "is_satisfiable": result.is_sat,
            "errors": result.errors,
            "warnings": result.warnings,
            "suggestions": result.suggestions,
            "model": result.model if result.model else {}
        }
        
        return jsonify(result_dict)

    except Exception as e:
        return jsonify({"error": f"Verification failed: {str(e)}"}), 500
    finally:
        # Clean up the temporary directory
        if os.path.exists(temp_dir):
            shutil.rmtree(temp_dir)

# -----------------------------------------------------------------
# 5. RUN THE FLASK SERVER
# -----------------------------------------------------------------

if __name__ == '__main__':
    print("Starting HelioVerify server...")
    print("Access at: http://127.0.0.1:5000")
    app.run(debug=True, port=5000)