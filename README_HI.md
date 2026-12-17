# QR Code Based Online PDF Printing System

यह starter project इस workflow के लिए है: QR scan → online website → PDF upload → pages/copies → SMS OTP → online queue → Windows computer का Local Print Agent → USB printer.

## A. पहले समझ लें
- Website को HTTPS domain पर deploy करना होगा.
- Printer वाले Windows PC पर `print_agent.py` लगातार चालू रहना चाहिए.
- PC इंटरनेट से hosting तक outbound connection बनाता है; router में inbound port खोलने की जरूरत नहीं.
- Fast2SMS Smart OTP के लिए Fast2SMS account, API key और OTP template/OTP ID चाहिए. SMS provider का शुल्क/टेम्पलेट नियम लागू होंगे.
- Render पर persistent disk लगाएं; बिना persistent storage के SQLite और uploaded PDFs deploy/restart पर खो सकते हैं.
- यह शुरुआती single-office implementation है. Production में payment, pricing, retention cleanup, stronger admin auth, audit logs, malware scanning, rate limiting और queue locking hardening जोड़ें.

## B. Local testing (Windows)
1. Python 3.11 install करें.
2. इस folder में Command Prompt खोलें:
   `py -3.11 -m venv venv`
   `venv\\Scripts\\activate`
   `pip install -r requirements.txt`
3. `.env.example` की copy बनाकर `.env` नाम दें. FLASK_SECRET, AGENT_KEY और ADMIN_PASSWORD बदलें.
4. Fast2SMS में Smart OTP template बनाकर API key और OTP ID डालें.
5. Server चलाएं: `python app.py`
6. Browser में `http://127.0.0.1:5000` खोलें.

## C. Online hosting (Render example)
1. Project को GitHub repository में upload करें. `.env` या वास्तविक API keys कभी GitHub पर upload न करें.
2. Render पर New → Blueprint चुनकर repository connect करें; `render.yaml` service बनाएगा.
3. Render service के Environment में ये secrets सेट करें:
   - `FLASK_SECRET` = लंबी random string
   - `AGENT_KEY` = अलग लंबी random string
   - `FAST2SMS_API_KEY` = Fast2SMS API key
   - `FAST2SMS_OTP_ID` = Smart OTP template ID
   - `ADMIN_USER`, `ADMIN_PASSWORD` = मजबूत admin credentials
4. Persistent disk `/var/data` mount होना चाहिए; `UPLOAD_DIR` और `DB_PATH` render.yaml में दिए हैं.
5. Deploy के बाद HTTPS URL जांचें: `https://your-service.onrender.com/health`.
6. QR code में customer website का HTTPS URL encode करें. QR code बनाते समय अपने वास्तविक URL का उपयोग करें.

## D. Fast2SMS OTP setup
1. Fast2SMS account बनाएं और API key प्राप्त करें.
2. Smart OTP में SMS channel चुनकर OTP template बनाएं; OTP ID लें.
3. API key और OTP ID hosting Environment Variables में डालें.
4. OTP template, DLT/telecom compliance और account activation Fast2SMS के निर्देशानुसार पूरा करें.
5. पहले अपने ही नंबर पर वास्तविक SMS परीक्षण करें. Fast2SMS Smart OTP endpoints इस app में `/dev/otp/send` और `/dev/otp/verify` हैं.

## E. Windows printer computer setup
1. Printer driver install करें और Windows Test Page से प्रिंटर जांचें.
2. SumatraPDF install करें: https://www.sumatrapdfreader.org/download-free-pdf-viewer
3. इस project में `agent.env.example` की copy `agent.env` बनाएं.
4. `SERVER_URL` में hosting URL डालें (जैसे `https://your-service.onrender.com`).
5. `AGENT_KEY` में hosting वाला वही AGENT_KEY डालें.
6. `PRINTER_NAME` खाली रखने पर Windows default printer चुना जाएगा. अन्यथा Windows में printer का exact नाम भरें.
7. Agent dependencies install करें:
   `py -3.11 -m venv agent-venv`
   `agent-venv\\Scripts\\activate`
   `pip install requests python-dotenv`
8. Agent run करें:
   `set DOTENV_PATH=agent.env`
   `python print_agent.py`
   **महत्वपूर्ण:** इस version में agent dotenv default `.env` पढ़ता है. इसलिए agent folder में `agent.env` को `.env` नाम दें, या उसे अलग folder में रखें जहाँ server `.env` न हो.
9. Agent को Windows startup पर चलाने के लिए Task Scheduler में `python.exe print_agent.py` task बनाएं; "Run only when user is logged on" चुनें और printer PC को चालू रखें.

## F. QR Code बनाना
Python में:
`pip install qrcode[pil]`
`python -c "import qrcode; qrcode.make('https://YOUR-REAL-DOMAIN/').save('print-qr.png')"`
फिर `print-qr.png` प्रिंट करके काउंटर पर लगाएं.

## G. Admin
`https://your-domain/admin` पर login करें. Username/password `.env` में सेट करें. Dashboard में हाल के jobs और status दिखते हैं.

## H. Print status की सीमा
Agent `completed` तब लिखता है जब Windows/SumatraPDF print command सफलतापूर्वक submit हो जाती है. इसका अर्थ printer से कागज निकलने की hardware-level पुष्टि नहीं है. वास्तविक paper-out/jam confirmation के लिए printer-specific monitoring integration चाहिए.

## I. Troubleshooting
- OTP नहीं जा रहा: Fast2SMS API key, OTP ID, wallet, Smart OTP template और DLT/account approval जांचें.
- Agent unauthorized: server और agent का `AGENT_KEY` बिल्कुल समान हो.
- Print नहीं हो रहा: Windows default printer, driver, SumatraPDF path और printer online स्थिति जांचें.
- Queue pending है: Windows PC पर agent process और internet connection जांचें.
- Website पर upload error: hosting disk path और upload size limit जांचें.
