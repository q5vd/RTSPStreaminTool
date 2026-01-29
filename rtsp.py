#!/usr/bin/env python3

import socket
import re
import sys
import base64
import webbrowser
import os
import tempfile
from concurrent.futures import ThreadPoolExecutor, as_completed

try:
    from colorama import init, Fore, Style
    init(autoreset=True)
    COLORS_ENABLED = True
except ImportError:
    COLORS_ENABLED = False
    class Fore:
        RED = GREEN = YELLOW = CYAN = MAGENTA = BLUE = RESET = ""
    class Style:
        BRIGHT = RESET_ALL = ""


def print_banner():
    print("\n" + Fore.RED +  "="*80)
    print(Fore.RED  + """    ____  ___________  ____     ____   ___    _   __""")
    print(Fore.RED  + """   / __ \\/_  __/ ___/ / __ \\   / ___| / __/  / | / /""")
    print(Fore.RED  + """  / /_/ / / /  \\__ \\ / /_/ /   \\__ \\ / /    /  |/ / """)
    print(Fore.RED  + """ / _, _/ / /  ___/ // ____/   ___/ // /    / /|  /  """)
    print(Fore.RED  + """/_/ |_| /_/  /____//_/       /____/ \\__/  /_/ |_/   """)
    print(Fore.RED  + "\n                   Camera Stream Discovery Tool")
    print(Fore.RED  + "                        Created by: KHF-Alpha")
    print(Fore.RED  + "                         hackers.krd")
    print(Fore.RED  + "="*80 + Style.RESET_ALL + "\n")


COMMON_CREDENTIALS = [
    ('admin', 'admin', 'Generic/Default'),
    ('admin', '12345', 'Generic'),
    ('admin', '', 'Generic (no password)'),
    ('admin', 'password', 'Generic'),
    ('admin', '123456', 'Generic'),
    ('root', 'root', 'Generic'),
    ('root', 'admin', 'Generic'),
    ('root', '12345', 'Generic'),
    ('root', '', 'Generic (no password)'),
    ('admin', '12345', 'Hikvision'),
    ('admin', 'hik12345', 'Hikvision'),
    ('admin', 'hikadmin', 'Hikvision'),
    ('admin', 'admin', 'Dahua'),
    ('admin', '888888', 'Dahua'),
    ('666666', '666666', 'Dahua'),
    ('888888', '888888', 'Dahua'),
    ('admin', '', 'Foscam'),
    ('admin', 'foscam', 'Foscam'),
    ('root', 'pass', 'Axis'),
    ('root', 'root', 'Axis'),
    ('admin', '', 'D-Link'),
    ('admin', 'admin', 'D-Link'),
    ('admin', 'admin', 'TP-Link'),
    ('admin', 'admin', 'Amcrest'),
    ('admin', '', 'Reolink'),
    ('admin', 'admin', 'Reolink'),
    ('ubnt', 'ubnt', 'Ubiquiti'),
    ('root', '', 'Vivotek'),
    ('admin', '4321', 'Samsung'),
    ('root', '4321', 'Samsung'),
]


class RTSPClient:
    def __init__(self, ip, port=554, silent=False):
        self.ip = ip
        self.port = port
        self.cseq = 0
        self.sock = None
        self.silent = silent
        
    def connect(self):
        try:
            self.sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            self.sock.settimeout(5)
            self.sock.connect((self.ip, self.port))
            if not self.silent:
                print(f"[+] Connected to {self.ip}:{self.port}")
            return True
        except Exception as e:
            if not self.silent:
                print(f"[!] Connection failed: {e}")
            return False
    
    def disconnect(self):
        if self.sock:
            try:
                self.sock.close()
            except:
                pass
    
    def send_request(self, method, url, extra_headers=""):
        self.cseq += 1
        request = f"{method} {url} RTSP/1.0\r\n"
        request += f"CSeq: {self.cseq}\r\n"
        if extra_headers:
            request += extra_headers
        request += "\r\n"
        
        try:
            self.sock.send(request.encode())
            response = self.sock.recv(4096).decode('utf-8', errors='ignore')
            return response
        except Exception as e:
            if not self.silent:
                print(f"[!] Request failed: {e}")
            return None
    
    def test_stream_path(self, path):
        rtsp_url = f"rtsp://{self.ip}:{self.port}{path}"
        
        response = self.send_request("OPTIONS", rtsp_url)
        if not response or "200 OK" not in response:
            return None
        
        response = self.send_request("DESCRIBE", rtsp_url, "Accept: application/sdp\r\n")
        if not response or "200 OK" not in response:
            return None
        
        info = {
            'url': rtsp_url,
            'path': path,
            'response': response,
            'verified': False
        }
        
        server_match = re.search(r'Server:\s*([^\r\n]+)', response)
        if server_match:
            info['server'] = server_match.group(1)
        
        if 'H264' in response or 'h264' in response:
            info['video_codec'] = 'H264'
        elif 'H265' in response or 'h265' in response:
            info['video_codec'] = 'H265'
        
        res_match = re.search(r'framesize:\d+\s+(\d+)-(\d+)', response)
        if res_match:
            info['resolution'] = f"{res_match.group(1)}x{res_match.group(2)}"
        
        if 'PCMA' in response:
            info['audio_codec'] = 'PCMA (G.711)'
        elif 'PCMU' in response:
            info['audio_codec'] = 'PCMU (G.711)'
        elif 'AAC' in response:
            info['audio_codec'] = 'AAC'
        
        return info
    
    def verify_stream_playable(self, path):
        rtsp_url = f"rtsp://{self.ip}:{self.port}{path}"
        
        try:
            response = self.send_request("DESCRIBE", rtsp_url, "Accept: application/sdp\r\n")
            if not response or "200 OK" not in response:
                return False
            
            video_track = rtsp_url
            if "trackID=0" in response:
                video_track = f"{rtsp_url}/trackID=0"
            
            headers = "Transport: RTP/AVP;unicast;client_port=8000-8001\r\n"
            response = self.send_request("SETUP", video_track, headers)
            if not response or "200 OK" not in response:
                return False
            
            session_match = re.search(r'Session:\s*([^;\r\n]+)', response)
            if not session_match:
                return False
            
            session_id = session_match.group(1)
            
            headers = f"Session: {session_id}\r\n"
            headers += "Range: npt=0.000-\r\n"
            response = self.send_request("PLAY", rtsp_url, headers)
            
            headers = f"Session: {session_id}\r\n"
            self.send_request("TEARDOWN", rtsp_url, headers)
            
            if response and "200 OK" in response:
                return True
            
            return False
        except:
            return False


def open_stream(url):
    try:
        import cv2
        print(Fore.CYAN + f"    [*] Opening stream with OpenCV...")
        
        cap = cv2.VideoCapture(url)
        if not cap.isOpened():
            raise Exception("Failed to open stream")
        
        window_name = "RTSP Stream - Press 'q' to quit or close window"
        cv2.namedWindow(window_name, cv2.WINDOW_NORMAL)
        
        print(Fore.GREEN + f"    [*] Stream opened! Press 'q' or close window to exit")
        
        while True:
            ret, frame = cap.read()
            if not ret:
                print(Fore.RED + f"    [!] Stream ended or connection lost")
                break
            
            cv2.imshow(window_name, frame)
            
            if cv2.getWindowProperty(window_name, cv2.WND_PROP_VISIBLE) < 1:
                break
            
            if cv2.waitKey(1) & 0xFF == ord('q'):
                break
        
        cap.release()
        cv2.destroyAllWindows()
        return True
    except ImportError:
        print(Fore.RED + f"    [!] OpenCV not installed. Install with: pip install opencv-python")
    except Exception as e:
        print(Fore.RED + f"    [!] OpenCV error: {e}")
    
    try:
        webbrowser.open(url)
        print(f"    [*] Opening with default player...")
        return True
    except:
        pass
    
    try:
        temp_dir = tempfile.gettempdir()
        strm_file = os.path.join(temp_dir, "rtsp_stream.strm")
        with open(strm_file, 'w') as f:
            f.write(url)
        os.startfile(strm_file)
        print(f"    [*] Opening with .strm file...")
        return True
    except:
        pass
    
    return False


def test_credentials(ip, port=554):
    print(f"\n{'='*60}")
    print(f"  Testing Common Credentials for {ip}:{port}")
    print(f"{'='*60}\n")
    
    working_creds = []
    
    for username, password, brand in COMMON_CREDENTIALS:
        if password:
            rtsp_url = f"rtsp://{username}:{password}@{ip}:{port}/"
            cred_display = f"{username}:{password}"
        else:
            rtsp_url = f"rtsp://{username}@{ip}:{port}/"
            cred_display = f"{username}:(blank)"
        
        print(f"[*] Testing {brand:20} - {cred_display:20}", end=" ... ")
        
        try:
            client = RTSPClient(ip, port)
            if not client.connect():
                print("CONN FAILED")
                continue
            
            if password:
                auth_string = f"{username}:{password}"
            else:
                auth_string = username
            
            auth_bytes = auth_string.encode('utf-8')
            auth_b64 = base64.b64encode(auth_bytes).decode('utf-8')
            
            client.cseq += 1
            request = f"OPTIONS rtsp://{ip}:{port}/ RTSP/1.0\r\n"
            request += f"CSeq: {client.cseq}\r\n"
            request += f"Authorization: Basic {auth_b64}\r\n"
            request += "\r\n"
            
            client.sock.send(request.encode())
            response = client.sock.recv(4096).decode('utf-8', errors='ignore')
            
            client.disconnect()
            
            if "200 OK" in response:
                print("SUCCESS!")
                working_creds.append({
                    'username': username,
                    'password': password,
                    'brand': brand,
                    'url_base': f"rtsp://{username}:{password}@{ip}:{port}" if password else f"rtsp://{username}@{ip}:{port}"
                })
            elif "401" in response:
                print("AUTH FAILED")
            else:
                print("UNKNOWN")
                
        except Exception as e:
            print(f"ERROR: {e}")
    
    if working_creds:
        print(f"\n[+] Found {len(working_creds)} working credential(s)!\n")
        for cred in working_creds:
            pwd_display = cred['password'] if cred['password'] else '(blank)'
            print(f"  + {cred['username']}:{pwd_display} ({cred['brand']})")
    else:
        print("\n[!] No working credentials found")
        print("[*] Camera may use non-default credentials or no authentication")
    
    return working_creds


def discover_streams(ip, port=554, credentials=None):
    common_paths = [
        '/11', '/live', '/stream1', '/stream2', '/h264', '/h265', '/video',
        '/1', '/0', '/live/ch00_0', '/live.sdp', '/',
        '/cam/realmonitor?channel=1&subtype=0', '/cam/realmonitor?channel=1&subtype=1',
        '/cam/realmonitor', '/cam/realmonitor?channel=0&subtype=0',
        '/live/ch00_1', '/live/av0',
        '/Streaming/Channels/101', '/Streaming/Channels/102',
        '/Streaming/Channels/1', '/Streaming/Channels/2',
        '/Streaming/Channels/201', '/Streaming/Channels/301',
        '/h264/ch1/main/av_stream', '/h264/ch1/sub/av_stream',
        '/ISAPI/Streaming/channels/101', '/ISAPI/Streaming/channels/102',
        '/onvif1', '/onvif2', '/onvif/profile1', '/onvif/profile2',
        '/axis-media/media.amp', '/mpeg4', '/mjpeg',
        '/video1', '/video2', '/ch0', '/ch1',
    ]
    
    working_streams = []
    
    def test_path(path):
        client = RTSPClient(ip, port, silent=True)
        if not client.connect():
            client.disconnect()
            return None
        
        info = client.test_stream_path(path)
        
        if info:
            client.disconnect()
            client = RTSPClient(ip, port, silent=True)
            if not client.connect():
                return None
            
            if client.verify_stream_playable(path):
                info['verified'] = True
                client.disconnect()
                return info
        
        client.disconnect()
        return None
    
    # Use ThreadPoolExecutor for parallel scanning (10 threads)
    with ThreadPoolExecutor(max_workers=10) as executor:
        future_to_path = {executor.submit(test_path, path): path for path in common_paths}
        
        for future in as_completed(future_to_path):
            info = future.result()
            if info:
                working_streams.append(info)
                
                print(Fore.GREEN + Style.BRIGHT + f"[+] {info['url']}")
                if 'video_codec' in info:
                    codec_info = info['video_codec']
                    if 'resolution' in info:
                        codec_info += f" @ {info['resolution']}"
                    print(Fore.GREEN + f"    {codec_info}")
                
                if len(working_streams) == 1:
                    open_stream(info['url'])
    
    return working_streams


def main():
    print_banner()
    
    auto_mode = False
    if len(sys.argv) > 1:
        target_ip = sys.argv[1]
        auto_mode = True
        print(Fore.CYAN + f"[*] Scanning {target_ip}:554\n")
    else:
        target_ip = input("Enter camera IP address: ").strip()
    
    if not target_ip:
        print(Fore.RED + "[!] No IP address provided")
        return
    
    if auto_mode:
        target_port = 554
    else:
        port_input = input("Enter RTSP port (default: 554): ").strip()
        target_port = int(port_input) if port_input else 554
    
    test_creds = False
    if not auto_mode:
        cred_input = input("\n[?] Test common credentials? (y/n, default: n): ").strip().lower()
        test_creds = cred_input == 'y'
    
    working_credentials = None
    if test_creds:
        working_credentials = test_credentials(target_ip, target_port)
        if working_credentials:
            print(f"\n[*] Will use credentials: {working_credentials[0]['username']}:{working_credentials[0]['password'] or '(blank)'}")
    
    streams = discover_streams(target_ip, target_port, working_credentials)
    
    if not streams:
        print(Fore.RED + "[!] No working streams found")
        if not test_creds and not auto_mode:
            print(Fore.YELLOW + "[*] Camera may require authentication or be offline")
        return
    
    print(Fore.GREEN + Style.BRIGHT + f"\n[+] Found {len(streams)} working stream(s)!")
    
    for i, stream in enumerate(streams, 1):
        print(f"\n{i}. {stream['url']}")
        if 'video_codec' in stream:
            codec_info = stream['video_codec']
            if 'resolution' in stream:
                codec_info += f" @ {stream['resolution']}"
            print(f"   {codec_info}")
        if 'audio_codec' in stream:
            print(f"   Audio: {stream['audio_codec']}")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n\n[*] Interrupted by user")
    except Exception as e:
        print(f"\n[!] Error: {e}")
