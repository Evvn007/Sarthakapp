import os
import glob
import shutil
import threading
import logging
from flask import Flask, request, render_template_string, jsonify
from mega import Mega
from yt_dlp import YoutubeDL

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')

app = Flask(__name__)

# Fetch credentials securely from Environment Variables
MAIN_MEGA_EMAIL = os.environ.get("MAIN_MEGA_EMAIL", "")
MAIN_MEGA_PASSWORD = os.environ.get("MAIN_MEGA_PASSWORD", "")

HTML_TEMPLATE = """
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Cloud Auto Transfer</title>
    <style>
        * { box-sizing: border-box; margin: 0; padding: 0; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; }
        body { background-color: #0f172a; color: #f8fafc; display: flex; justify-content: center; align-items: center; min-height: 100vh; padding: 20px; }
        .container { background: #1e293b; border: 1px solid #334155; border-radius: 16px; padding: 28px; width: 100%; max-width: 440px; box-shadow: 0 20px 25px -5px rgba(0, 0, 0, 0.5); }
        h2 { font-size: 1.5rem; font-weight: 700; color: #38bdf8; text-align: center; margin-bottom: 8px; }
        p.subtitle { font-size: 0.85rem; color: #94a3b8; text-align: center; margin-bottom: 24px; }
        .input-group { margin-bottom: 16px; }
        label { display: block; font-size: 0.85rem; font-weight: 600; margin-bottom: 8px; color: #cbd5e1; }
        input[type="text"], select { width: 100%; padding: 14px; border-radius: 10px; border: 1px solid #475569; background: #0f172a; color: #fff; font-size: 0.95rem; outline: none; }
        input[type="text"]:focus, select:focus { border-color: #38bdf8; }
        button { width: 100%; padding: 14px; border-radius: 10px; border: none; background: #0284c7; color: white; font-size: 1rem; font-weight: 600; cursor: pointer; margin-top: 8px; }
        button:disabled { background: #475569; cursor: not-allowed; }
        #status-box { margin-top: 20px; padding: 12px; border-radius: 8px; background: #0f172a; border: 1px solid #334155; font-size: 0.85rem; color: #38bdf8; text-align: center; display: none; }
        #customFolderGroup { display: none; }
    </style>
</head>
<body>
    <div class="container">
        <h2>Zero-Data Cloud Transfer</h2>
        <p class="subtitle">Direct Server-to-MEGA Transfer</p>
        
        <div class="input-group">
            <label for="mediaUrl">Video / Playlist Link</label>
            <input type="text" id="mediaUrl" placeholder="Paste YouTube, Insta link...">
        </div>

        <div class="input-group">
            <label for="quality">Quality Preference</label>
            <select id="quality">
                <option value="1080">1080p (Best Combined)</option>
                <option value="720" selected>720p (HD Fast - Recommended)</option>
                <option value="480">480p (SD Light)</option>
                <option value="360">360p (Low Data)</option>
            </select>
        </div>

        <div class="input-group">
            <label for="folderSelect">Destination MEGA Folder</label>
            <select id="folderSelect" onchange="toggleCustomFolder(this)">
                <option value="Class 11 Accounts - General">Class 11 Accounts - General</option>
                <option value="Class 11 Accounts - Financial Statements">Class 11 Accounts - Financial Statements</option>
                <option value="Class 11 Accounts - Journal & Ledger">Class 11 Accounts - Journal & Ledger</option>
                <option value="Class 11 Accounts - BRS & Trial Balance">Class 11 Accounts - BRS & Trial Balance</option>
                <option value="CUSTOM">+ Create New Custom Folder...</option>
            </select>
        </div>

        <div class="input-group" id="customFolderGroup">
            <label for="customFolderName">New Folder Name</label>
            <input type="text" id="customFolderName" placeholder="Type new folder name...">
        </div>
        
        <button id="btn" onclick="startProcess()">Start Transfer</button>
        <div id="status-box"></div>
    </div>

    <script>
        function toggleCustomFolder(elem) {
            const customGroup = document.getElementById('customFolderGroup');
            customGroup.style.display = (elem.value === 'CUSTOM') ? 'block' : 'none';
        }

        function startProcess() {
            const url = document.getElementById('mediaUrl').value.trim();
            const quality = document.getElementById('quality').value;
            const folderSelect = document.getElementById('folderSelect').value;
            const customFolder = document.getElementById('customFolderName').value.trim();
            const statusBox = document.getElementById('status-box');
            const btn = document.getElementById('btn');

            let targetFolder = folderSelect;
            if (folderSelect === 'CUSTOM') {
                if (!customFolder) {
                    alert("Please enter a custom folder name!");
                    return;
                }
                targetFolder = customFolder;
            }

            if (!url) {
                alert("Please enter a video link!");
                return;
            }

            btn.disabled = true;
            statusBox.style.display = "block";
            statusBox.innerText = "Task started in background... Zero phone data used!";

            fetch('/start-download', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ url: url, quality: quality, folder: targetFolder })
            })
            .then(res => res.json())
            .then(data => {
                statusBox.innerText = data.message;
                setTimeout(() => { btn.disabled = false; }, 4000);
            })
            .catch(err => {
                statusBox.innerText = "Error initiating task!";
                btn.disabled = false;
            });
        }
    </script>
</body>
</html>
"""


def auto_process_task(url, quality, target_folder_name):
    thread_id = threading.get_ident()
    downloads_dir = f"temp_downloads_{thread_id}"
    os.makedirs(downloads_dir, exist_ok=True)

    if quality == "1080":
        format_str = 'best[ext=mp4][height<=1080]/best[height<=1080]/best'
    elif quality == "720":
        format_str = 'best[ext=mp4][height<=720]/best[height<=720]/best'
    elif quality == "480":
        format_str = 'best[ext=mp4][height<=480]/best[height<=480]/best'
    else:
        format_str = 'best[ext=mp4][height<=360]/best[height<=360]/best'

    try:
        if not MAIN_MEGA_EMAIL or not MAIN_MEGA_PASSWORD:
            logging.error("MEGA Credentials missing! Please set MAIN_MEGA_EMAIL and MAIN_MEGA_PASSWORD env variables.")
            return

        logging.info("Logging into MEGA Account...")
        mega = Mega()
        m_main = mega.login(MAIN_MEGA_EMAIL, MAIN_MEGA_PASSWORD)

        logging.info(f"Checking for folder: {target_folder_name}")
        files = m_main.get_files()
        dest_node = None

        if files:
            for file_id, file_data in files.items():
                if isinstance(file_data, dict) and file_data.get('a') and file_data['a'].get('n') == target_folder_name and file_data.get('t') == 1:
                    dest_node = file_id
                    break

        if not dest_node:
            logging.info(f"Folder not found. Creating new folder: {target_folder_name}")
            created_folder = m_main.create_folder(target_folder_name)
            if isinstance(created_folder, dict) and target_folder_name in created_folder:
                dest_node = created_folder[target_folder_name]
            elif isinstance(created_folder, dict):
                dest_node = list(created_folder.values())[0]
            else:
                dest_node = created_folder

        logging.info(f"Starting yt-dlp download for URL: {url}")
        ydl_opts = {
            'outtmpl': f'{downloads_dir}/%(title).40s_%(id)s.%(ext)s',
            'ignoreerrors': True,
            'format': format_str,
            'quiet': True,
            'no_warnings': True
        }

        with YoutubeDL(ydl_opts) as ydl:
            ydl.download([url])

        downloaded_files = glob.glob(f"{downloads_dir}/*")
        if not downloaded_files:
            logging.error("No files were downloaded. Check if URL is supported or valid.")
            return

        for file_path in downloaded_files:
            logging.info(f"Uploading {file_path} to MEGA folder '{target_folder_name}'...")
            m_main.upload(file_path, dest_node)

        logging.info("SUCCESS: All files uploaded and auto-cleaned successfully!")

    except Exception as e:
        logging.error(f"Error during execution: {str(e)}")
    finally:
        if os.path.exists(downloads_dir):
            shutil.rmtree(downloads_dir, ignore_errors=True)


@app.route('/')
def index():
    return render_template_string(HTML_TEMPLATE)


@app.route('/start-download', methods=['POST'])
def start_download():
    data = request.get_json() or {}
    url = data.get('url')
    quality = data.get('quality', '720')
    folder = data.get('folder', 'Class 11 Accounts - General')

    if not url:
        return jsonify({"message": "Invalid or empty URL"}), 400

    threading.Thread(target=auto_process_task, args=(url, quality, folder)).start()
    return jsonify({"message": f"Transfer started! Downloading & moving to '{folder}' in MEGA..."}), 200


if __name__ == '__main__':
    port = int(os.environ.get('PORT', 5000))
    app.run(host='0.0.0.0', port=port)
