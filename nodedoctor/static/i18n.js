"use strict";
// Page language (Settings > Appearance > Language). English is the source text in the HTML and
// app.js. Vietnamese replaces whole text nodes and title/placeholder/aria-label attributes whose
// English text is listed below, or matches one of the patterns, as the page renders. Anything not
// listed (node names, addresses, logs, the doctor's longer advice) stays as it is.
// Switching back to English reloads the page.
const I18N = (() => {
  const VI = {
    // top bar, footer, panel titles
    "Linux Node Doctor": "Linux Node Doctor",
    "Network": "Mạng", "Terminal": "Terminal", "Settings": "Cài đặt", "Check now": "Kiểm tra",
    "Check the node now (r)": "Kiểm tra node ngay (r)", "Settings (s)": "Cài đặt (s)",
    "Network: live ledger activity and consensus (n)": "Mạng: hoạt động ledger và consensus theo thời gian thực (n)",
    "Terminal: ssh to the node and pi-node status (t)": "Terminal: SSH vào node và xem pi-node status (t)",
    "DEMO DATA": "DỮ LIỆU DEMO", "on this node": "tại node", "via agent": "qua agent", "this copy": "bản này",
    "Which copy of Node Doctor this page belongs to": "Trang này thuộc bản cài Node Doctor nào",
    "Running on the Linux node itself": "Đang chạy trực tiếp trên node Linux",
    "Pi Desktop app reading facts from the Linux node's agent": "Ứng dụng Pi Desktop, lấy dữ liệu từ agent trên node Linux",
    "Pi Desktop (SoloHost) copy: network checks only": "Bản Pi Desktop (SoloHost): chỉ kiểm tra qua mạng",
    "health": "tình trạng", "checks": "kiểm tra", "system": "hệ thống", "sync lag · 24 h": "độ trễ đồng bộ · 24 giờ",
    "(ledgers behind mainnet, under 10 is in sync)": "(số ledger chậm so với mainnet; dưới 10 là đã đồng bộ)",
    "events": "sự kiện", "ledger": "ledger", "container": "container", "ports 31400-31409": "cổng 31400-31409",
    "doctor": "chẩn đoán", "history": "lịch sử", "nodes": "node", "network": "mạng", "terminal": "terminal",
    "settings": "cài đặt", "check now": "kiểm tra", "update": "cập nhật",
    "7-day history": "7 ngày", "Ask doctor": "Chẩn đoán", "Feedback": "Phản hồi", "Grafana": "Grafana",
    "Read-only. Never asks for your seed phrase, passphrase or wallet keys.":
      "Chỉ đọc. Không bao giờ yêu cầu seed phrase, passphrase hay khóa ví.",
    "Open your Grafana dashboard (g)": "Mở dashboard Grafana (g)",
    "All your nodes on one page (m)": "Tất cả node trên một trang (m)",
    "Uptime for the last 7 days and the list of incidents (h)": "Uptime 7 ngày qua và danh sách sự cố (h)",
    "Report a problem or suggest an idea (f)": "Báo lỗi hoặc đề xuất tính năng (f)",
    "Health over the last 24 hours": "Tình trạng trong 24 giờ qua", "Sync lag over the last 24 hours": "Độ trễ đồng bộ trong 24 giờ qua",
    "A newer version is available. Open Settings to update.": "Đã có phiên bản mới. Mở Cài đặt để cập nhật.",
    "Maintenance mode: alerts paused. Open Settings to end it.": "Chế độ bảo trì: cảnh báo đang tạm dừng. Mở Cài đặt để tắt.",
    "Connect to your Linux node": "Kết nối tới node Linux",
    "Enter the address and token of the Node Doctor agent on your Linux node": "Nhập địa chỉ và token của agent Node Doctor trên node Linux",
    "Checking your node...": "Đang kiểm tra node...", "checking the node...": "đang kiểm tra node...", "connecting...": "đang kết nối...",
    "Press": "Nhấn", "or": "hoặc", "for a plain-language explanation and fix steps.": "để xem giải thích dễ hiểu và các bước xử lý.",
    "Uses built-in advice. Set an AI model in the settings for a fuller explanation.":
      "Đang dùng bộ quy tắc có sẵn. Cấu hình mô hình AI trong Cài đặt để có phân tích chi tiết hơn.",
    "Uses the AI model you chose. Only the check results are sent.": "Đang dùng mô hình AI bạn đã chọn. Chỉ gửi đi kết quả kiểm tra.",
    "The doctor could not answer right now.": "Hiện chưa chẩn đoán được.",

    // health and checks
    "Your node is healthy": "Node hoạt động ổn định", "Your node needs a look": "Node cần được kiểm tra",
    "Your node has a problem": "Node đang gặp sự cố", "Can't reach your node": "Không kết nối được tới node",
    "Can't tell yet": "Chưa đủ dữ liệu", "all healthy": "ổn định", "since monitoring started": "từ lúc bắt đầu giám sát",
    "Sync": "Đồng bộ", "Peer port": "Cổng peer", "Node API (Horizon)": "API node (Horizon)", "History archive": "History archive",
    "Pi mainnet": "Pi mainnet", "Node container": "Container node", "Consensus": "Consensus", "Peer connections": "Kết nối peer",
    "Disk space": "Dung lượng ổ đĩa", "Clock sync": "Đồng bộ thời gian",
    "in sync": "đã đồng bộ", "in sync ✓": "đã đồng bộ ✓", "reachable": "truy cập được", "answering": "phản hồi tốt",
    "running": "đang chạy", "enough space": "còn đủ", "synced": "đã đồng bộ", "unreachable": "không truy cập được",
    "not answering": "không phản hồi", "not running": "không chạy", "stopped": "đã dừng", "unknown": "không rõ",
    "network stall": "mạng Pi tạm ngưng", "waiting · Pi network paused": "đang chờ · mạng Pi tạm ngưng",
    "whole network stopped closing ledgers": "toàn mạng ngừng đóng ledger",

    // system, ledger, container, ports panels
    "load": "tải", "mem": "RAM", "swap": "swap", "disk /": "đĩa /",
    "swap is full but memory is free: no action needed": "swap đầy nhưng RAM còn trống: không cần xử lý",
    "Swap in use while memory is free is normal: Linux leaves idle pages there. It matters only when memory is short too.":
      "Swap được dùng trong khi RAM còn trống là bình thường: Linux để các trang nhớ nhàn rỗi ở đó. Chỉ đáng lo khi RAM cũng thiếu.",
    "idle pages parked on disk; high use matters only when memory is short too":
      "các trang nhớ nhàn rỗi được đưa ra đĩa; mức dùng cao chỉ đáng lo khi RAM cũng thiếu",
    "status": "trạng thái", "this node": "node này", "mainnet": "mainnet", "behind": "chậm", "last close": "đóng lần cuối",
    "protocol": "giao thức", "upgrade": "nâng cấp", "ingest lag": "độ trễ ingest", "core": "core", "horizon": "horizon",
    "name": "tên", "state": "trạng thái", "up": "uptime", "restarts": "restart", "cpu": "cpu", "errors": "lỗi", "image": "image",
    "open": "mở", "closed": "đóng", "peer": "peer", "history archive": "history archive",
    "Open = accepts a connection from this app. Ports 31401-31403 are the ones the node uses.":
      "Mở = cổng nhận được kết nối từ ứng dụng này. Node dùng các cổng 31401-31403.",
    "No changes in the last 24 h.": "Không có thay đổi trong 24 giờ qua.", "No data yet.": "Chưa có dữ liệu.",
    "no data": "không có dữ liệu", "no data yet": "chưa có dữ liệu", "node unreachable": "không kết nối được tới node",
    "not scanned": "chưa quét", "not recorded": "chưa ghi nhận", "not monitored": "không giám sát",
    "ufw installed but inactive": "ufw đã cài nhưng chưa kích hoạt",

    // dialogs: buttons and common words
    ". Kept on this machine only, never shown again.": ". Chỉ lưu trên máy này và không hiển thị lại.",
    "On that node:": "Trên node đó:", "Ports 31400 to 31409": "Cổng 31400 đến 31409", "what is wrong": "vấn đề",
    "Close": "Đóng", "Save": "Lưu", "Cancel": "Hủy", "Copy": "Sao chép", "Copy report": "Sao chép báo cáo",
    "Report copied.": "Đã sao chép báo cáo.", "Open in Terminal": "Mở bằng Terminal", "remove": "xóa",
    "Nodes": "Các node", "History": "Lịch sử", "Incidents": "Sự cố",
    "uptime by day": "uptime theo ngày", "share of checks without a failure": "tỷ lệ lần kiểm tra không lỗi",
    "incidents": "sự cố", "started": "bắt đầu", "lasted": "kéo dài", "cause": "nguyên nhân", "what failed": "mục lỗi",
    "your node": "node của bạn", "Pi network": "mạng Pi", "No incidents in the last 7 days.": "Không có sự cố trong 7 ngày qua.",
    "Kept on this machine for 7 days.": "Lưu trên máy này trong 7 ngày.",
    // false alarms (0.9.4)
    "incidents and warnings": "sự cố và cảnh báo", "Incidents and warnings": "Sự cố và cảnh báo", "action": "thao tác",
    "warning": "cảnh báo", "false alarm": "báo động giả", "undo": "hoàn tác",
    "marked as false alarm": "đã đánh dấu báo động giả",
    "No incidents or warnings in the last 7 days.": "Không có sự cố hay cảnh báo trong 7 ngày qua.",
    "Marked as a false alarm.": "Đã đánh dấu là báo động giả.", "Counted again.": "Đã tính lại.",
    "Count this period again": "Tính lại khoảng thời gian này",
    "Count this period as healthy time. It stays listed here and can be undone.":
      "Tính khoảng thời gian này là thời gian ổn định. Mục này vẫn hiển thị tại đây và có thể hoàn tác.",
    "This one is still going. Mark it after it has ended.": "Mục này vẫn đang diễn ra. Hãy đánh dấu sau khi nó kết thúc.",
    "No such period in the history.": "Không có khoảng thời gian này trong lịch sử.",
    "The Linux node has no such period, or it is still going.": "Node Linux không có khoảng thời gian này, hoặc nó vẫn đang diễn ra.",
    "The Linux node did not answer. Try again.": "Node Linux không phản hồi. Vui lòng thử lại.",
    "No such mark.": "Không có đánh dấu này.", "Could not save it.": "Không lưu được.",
    "From the node itself, kept there for 7 days.": "Dữ liệu từ chính node, lưu tại đó trong 7 ngày.",
    "Not enough data yet. Check back in a few minutes.": "Chưa đủ dữ liệu. Vui lòng xem lại sau vài phút.",
    "Time when Node Doctor itself was not running is shown as not monitored, never as healthy. A stall of the whole Pi network is not counted against your node.":
      "Khoảng thời gian Node Doctor không chạy được ghi là không giám sát, không tính là ổn định. Khi toàn mạng Pi tạm ngưng, node của bạn không bị tính lỗi.",
    "activity": "hoạt động", "consensus": "consensus", "peers": "peer", "peers in/out": "peer vào/ra", "score": "điểm",
    "checked": "đã kiểm tra", "node": "node", "Address": "Địa chỉ", "Name": "Tên", "Add node": "Thêm node", "add a node": "thêm node",
    "This node": "Node này", "e.g. backup-node": "ví dụ: backup-node",
    "The other node's IP. Port 18432 (its agent) is added for you.": "IP của node cần thêm. Cổng 18432 (agent của node đó) được tự động thêm.",
    "This node and every node you add. Each extra node runs Linux Node Doctor in agent mode; this page asks its agent with the node's token. Refreshed every 10 seconds.":
      "Node này và các node bạn thêm vào. Mỗi node thêm vào chạy Linux Node Doctor ở chế độ agent; trang này truy vấn agent bằng token của node đó. Làm mới mỗi 10 giây.",
    "What your own node sees on the network right now. Counts and times only; no accounts or transaction contents are read.":
      "Những gì node của bạn đang ghi nhận trên mạng. Chỉ gồm số liệu và thời gian; không đọc tài khoản hay nội dung giao dịch.",
    "Operations per ledger": "Số operation mỗi ledger", "operations per ledger, last": "số operation mỗi ledger, trong", "5 min": "5 phút",
    "peer details": "chi tiết peer", "pi-node status": "pi-node status", "Latest pi-node status report": "Kết quả pi-node status mới nhất",
    "Node Doctor never runs commands for you. This opens your own terminal with your own SSH keys.":
      "Node Doctor không tự chạy lệnh thay bạn. Nút này mở terminal trên máy bạn, dùng SSH key của bạn.",
    "Report a problem": "Báo lỗi", "Install problem": "Lỗi cài đặt", "Suggest an idea": "Đề xuất tính năng", "app report": "báo cáo ứng dụng",
    "App report to include with your feedback": "Báo cáo ứng dụng đính kèm phản hồi",
    "versions and check results; addresses are masked, no tokens": "phiên bản và kết quả kiểm tra; địa chỉ đã được che, không chứa token",
    "Tell us what is hard, broken or missing. Node Doctor sends nothing by itself: you choose what to post, on the project's public GitHub page.":
      "Hãy cho chúng tôi biết điểm nào khó dùng, bị lỗi hoặc còn thiếu. Node Doctor không tự gửi dữ liệu: bạn quyết định nội dung đăng lên trang GitHub công khai của dự án.",
    "The buttons open GitHub in your browser with the report filled in. You need a free GitHub account. Never post your agent token, wallet phrase or node seed.":
      "Các nút bên dưới mở GitHub trên trình duyệt với báo cáo đã điền sẵn. Cần có tài khoản GitHub (miễn phí). Tuyệt đối không đăng token agent, seed phrase của ví hay seed của node.",

    // Settings
    "Settings sections": "Các mục cài đặt", "Node": "Node", "Monitoring": "Giám sát", "Alerts": "Cảnh báo",
    "Appearance": "Giao diện", "Update": "Cập nhật",
    "Tell Node Doctor about your Linux node. Saved on this machine only.": "Khai báo thông tin node Linux cho Node Doctor. Chỉ lưu trên máy này.",
    "Node name": "Tên node", "Shown in the top bar. Handy if you run more than one node.": "Hiển thị trên thanh tiêu đề. Hữu ích khi bạn vận hành nhiều node.",
    "Node address": "Địa chỉ node",
    "IP or host name of the machine running the node. 127.0.0.1 if it is this machine.": "IP hoặc hostname của máy chạy node. Dùng 127.0.0.1 nếu là máy này.",
    "Leave empty to use the agent's address.": "Để trống để dùng địa chỉ của agent.",
    "Linux node agent": "Agent của node Linux", "empty = Node address, port 18432": "để trống = địa chỉ node, cổng 18432",
    "Usually leave empty: with a token, Node Doctor talks to the agent at the Node address on port 18432. Fill in only if the agent is elsewhere (an IP is enough).":
      "Thường để trống: khi đã có token, Node Doctor kết nối tới agent tại địa chỉ node, cổng 18432. Chỉ nhập khi agent chạy ở địa chỉ khác (chỉ cần IP).",
    "Agent token": "Token agent", "Paste the token the installer printed.": "Dán token do trình cài đặt in ra.",
    "Token saved and hidden. Leave the field as it is to keep it, paste a new token to replace it, or type - to remove it.":
      "Token đã được lưu và ẩn đi. Giữ nguyên ô này để dùng tiếp, dán token mới để thay thế, hoặc nhập - để xóa.",
    "Node container": "Container node", "auto-detect": "tự động nhận diện",
    "Docker container name, e.g. mainnet. Empty = find the pi-node container automatically.":
      "Tên container Docker, ví dụ mainnet. Để trống = tự động tìm container pi-node.",
    "SSH login": "Tài khoản SSH", "user@192.168.1.20 or an ssh alias": "user@192.168.1.20 hoặc một SSH alias",
    "Used by the Terminal button. Empty = the node address. An alias from your ~/.ssh/config works too.":
      "Dùng cho nút Terminal. Để trống = địa chỉ node. Có thể dùng alias trong ~/.ssh/config.",
    "Check every": "Chu kỳ kiểm tra", "3 seconds (live)": "3 giây (thời gian thực)", "30 seconds": "30 giây", "1 minute": "1 phút", "5 minutes": "5 phút",
    "3 seconds checks your node almost continuously. The public Pi network is still asked only every 10 s, and history keeps one sample per 15 s.":
      "Ở mức 3 giây, node được kiểm tra gần như liên tục. API công khai của mạng Pi vẫn chỉ được gọi mỗi 10 giây, và lịch sử lưu một mẫu mỗi 15 giây.",
    "Incoming connections": "Kết nối inbound", "Expected (ports 31400-31409 forwarded)": "Có (đã forward cổng 31400-31409)",
    "Not expected (no port forwarding / CGNAT)": "Không (không forward cổng / CGNAT)",
    "If your internet provider does not allow incoming connections, choose \"Not expected\" to stop that warning.":
      "Nếu nhà mạng không cho phép kết nối inbound, chọn \"Không\" để tắt cảnh báo này.",
    "Disk warning at": "Ngưỡng cảnh báo ổ đĩa", "75% used": "đã dùng 75%", "80% used": "đã dùng 80%", "85% used": "đã dùng 85%", "90% used": "đã dùng 90%",
    "Grafana link": "URL Grafana", "found by itself (leave empty)": "tự động phát hiện (để trống)",
    "Leave empty: when Grafana answers on port 3000 of the Node address, the Grafana button at the bottom of the page appears by itself.":
      "Để trống: khi Grafana phản hồi tại cổng 3000 của địa chỉ node, nút Grafana ở cuối trang sẽ tự hiển thị.",
    "Fill in only for Grafana somewhere else.": "Chỉ nhập khi Grafana chạy ở địa chỉ khác.",
    "Not found on port 3000 of the Node address right now.": "Hiện chưa phát hiện Grafana tại cổng 3000 của địa chỉ node.",
    "Maintenance mode": "Chế độ bảo trì", "Off.": "Tắt.", "How long": "Thời lượng", "30 minutes": "30 phút", "1 hour": "1 giờ",
    "4 hours": "4 giờ", "24 hours": "24 giờ", "Until I end it": "Đến khi tôi tắt", "Start maintenance": "Bắt đầu bảo trì",
    "End maintenance": "Tắt bảo trì", "On until you end it. Alerts are paused.": "Đang bật cho đến khi bạn tắt. Cảnh báo đang tạm dừng.",
    "Pauses down/recovered alerts while you work on the node. Checks keep running and stay visible, but this time is not counted in uptime or incidents.":
      "Tạm dừng cảnh báo down/khôi phục trong lúc bạn thao tác trên node. Các lần kiểm tra vẫn chạy và vẫn hiển thị, nhưng khoảng thời gian này không tính vào uptime hay sự cố.",
    "Could not change it.": "Không thay đổi được.",
    "Alert link": "URL cảnh báo",
    "Optional. Phone alerts when the node goes down and recovers: an ntfy topic (https://ntfy.sh/your-topic), a Telegram bot link (https://api.telegram.org/bot<token>/sendMessage?chat_id=<id>), or a Discord or Slack webhook.":
      "Không bắt buộc. Gửi cảnh báo tới điện thoại khi node down và khi khôi phục: một topic ntfy (https://ntfy.sh/your-topic), URL bot Telegram (https://api.telegram.org/bot<token>/sendMessage?chat_id=<id>), hoặc webhook Discord hay Slack.",
    "Link saved and hidden. Leave the field as it is to keep it, paste a new link to replace it, or type - to remove it.":
      "URL đã được lưu và ẩn đi. Giữ nguyên ô này để dùng tiếp, dán URL mới để thay thế, hoặc nhập - để xóa.",
    "Weekly summary": "Báo cáo tuần", "Off": "Tắt", "On: Monday 09:00 to the alert link": "Bật: 09:00 thứ Hai, gửi tới URL cảnh báo",
    "Uptime, problems and Pi network pauses of the last 7 days. Uses this machine's clock.":
      "Uptime, sự cố và các lần mạng Pi tạm ngưng trong 7 ngày qua. Tính theo giờ của máy này.",
    "Send test alert": "Gửi cảnh báo thử", "Tests the saved link. Press Save first if you just changed it.":
      "Gửi thử tới URL đã lưu. Nếu vừa thay đổi, hãy nhấn Lưu trước.",
    "Theme": "Chủ đề", "Default (dark teal)": "Mặc định (xanh teal tối)", "Dracula": "Dracula", "Gruvbox": "Gruvbox", "Nord": "Nord",
    "Green screen": "Green screen (xanh lá cổ điển)", "Paper (light)": "Paper (sáng)",
    "Colours. Previewed as you choose; kept when you press Save.": "Bảng màu. Xem trước ngay khi chọn; áp dụng khi nhấn Lưu.",
    "Font": "Phông chữ", "Hermes (the theme's own font)": "Hermes (phông chữ gốc của chủ đề)",
    "System (Mac: SF Pro, Windows: Segoe UI)": "Hệ thống (Mac: SF Pro, Windows: Segoe UI)",
    "System monospace (Mac: SF Mono, Windows: Cascadia Mono)": "Monospace hệ thống (Mac: SF Mono, Windows: Cascadia Mono)",
    "Hermes keeps the original look. The four named fonts come with Linux Node Doctor, so they look the same on every computer.":
      "Hermes giữ nguyên giao diện gốc. Bốn phông chữ còn lại được đóng gói sẵn trong Linux Node Doctor nên hiển thị giống nhau trên mọi máy.",
    "Language": "Ngôn ngữ", "Language of this page. Applied when you press Save.": "Ngôn ngữ hiển thị. Áp dụng khi nhấn Lưu.",
    "Software update": "Cập nhật phần mềm", "Checking for a new version...": "Đang kiểm tra phiên bản mới...",
    "Automatic updates": "Tự động cập nhật", "Off: I press Update now": "Tắt: tôi tự nhấn Cập nhật ngay",
    "On: install new versions once a day": "Bật: tự cài phiên bản mới, mỗi ngày kiểm tra một lần",
    "Downloads only releases published on the project's GitHub main branch. Your settings and agent token are kept.":
      "Chỉ tải bản phát hành trên nhánh main của dự án trên GitHub. Cài đặt và token agent được giữ nguyên.",
    "Check for updates": "Kiểm tra cập nhật", "Update now": "Cập nhật ngay", "Starting within a minute...": "Sẽ bắt đầu trong vòng một phút...",
    "Could not check right now.": "Hiện chưa kiểm tra được.", "Could not start the update.": "Không khởi chạy được cập nhật.",
    "Could not save.": "Không lưu được.", "Could not save. Is Node Doctor still running?": "Không lưu được. Node Doctor có còn đang chạy không?",
    "Saved.": "Đã lưu.", "could not load settings": "không tải được cài đặt",
    "Node Doctor did not answer. Retrying.": "Node Doctor không phản hồi. Đang thử lại.",
    "connection lost · retrying": "mất kết nối · đang thử lại", "check failed · retrying": "kiểm tra lỗi · đang thử lại",
    "slow answer · retrying": "phản hồi chậm · đang thử lại", "live · checking...": "live · đang kiểm tra...",

    // 0.9.1: Trends
    "trends": "xu hướng", "Trends": "Xu hướng", "24 hours": "24 giờ", "7 days": "7 ngày", "Period": "Khoảng thời gian",
    "average": "trung bình", "peak": "cao nhất", "memory": "RAM", "container CPU": "CPU của container",
    "container memory": "RAM của container",
    "Load, memory and container use over 24 hours and 7 days (u)": "Tải, RAM và mức dùng của container trong 24 giờ và 7 ngày (u)",
    "How busy the node's machine has been. One reading every 5 minutes, kept for 7 days on the node. Numbers only.":
      "Máy chạy node bận đến mức nào. Mỗi 5 phút ghi một lần, lưu 7 ngày trên node. Chỉ lưu con số.",
    "No readings yet. The first one is taken within 5 minutes; a chart needs two.":
      "Chưa có số liệu. Lần ghi đầu tiên diễn ra trong vòng 5 phút; biểu đồ cần ít nhất hai lần ghi.",
    "processes wanting the CPU; steady above the core count means the machine is too busy":
      "số tiến trình đang chờ CPU; nếu thường xuyên cao hơn số core thì máy đang quá tải",
    "100% is one full core": "100% là trọn một core",
    "If that keeps up, restart the node's container at a quiet time or give the machine more memory.":
      "Nếu tiếp diễn, hãy khởi động lại container của node vào lúc vắng hoặc tăng RAM cho máy.",
    "The Linux node does not send resource readings yet: update Node Doctor on the node to 0.9.1 or newer.":
      "Node Linux chưa gửi số liệu tài nguyên: hãy cập nhật Node Doctor trên node lên 0.9.1 hoặc mới hơn.",
    // 0.9.2: quorum changes
    "quorum changes": "thay đổi quorum", "quorum change": "thay đổi quorum",
    "groups stopped overlapping": "các nhóm không còn giao nhau", "groups overlap again": "các nhóm đã giao nhau trở lại",
    // 0.9.0: strip, events, History
    "no failures or warnings": "không lỗi, không cảnh báo", "no warnings": "không cảnh báo",
    "all checks OK": "tất cả mục kiểm tra OK", "the node gave no ledger": "node không trả về ledger",
    "Pi network paused": "mạng Pi tạm ngưng", "last 24 h": "24 giờ qua", "last 7 days": "7 ngày qua",
    "today": "hôm nay", "now": "hiện tại", "nothing": "không có", "not monitored": "không giám sát",
    "whole network stopped closing ledgers": "toàn mạng ngừng đóng ledger", "not recorded": "không ghi nhận",
    "The doctor could not answer right now.": "Hiện chưa chẩn đoán được. Hãy thử lại sau.",
    "Thinking...": "Đang phân tích...",
    // the doctor's advice (nodedoctor/doctor.py); commands stay as typed
    "Check that the node's container is running: sudo docker ps  (or look at the node in Pi Desktop).":
      "Kiểm tra container của node có đang chạy không: sudo docker ps  (hoặc xem node trong Pi Desktop).",
    "Restart it: sudo docker restart <container name>": "Khởi động lại: sudo docker restart <container name>",
    "Restart it: sudo docker restart <container name>. A large gap can take hours to catch up.":
      "Khởi động lại: sudo docker restart <container name>. Nếu chậm nhiều ledger, node có thể mất vài giờ để bắt kịp.",
    "Forward TCP ports 31400 to 31409 on your router to the node's machine.":
      "Trên router, forward các cổng TCP 31400 đến 31409 về máy chạy node.",
    "Allow those ports in the node's firewall: sudo ufw allow 31400:31409/tcp":
      "Mở các cổng đó trên firewall của node: sudo ufw allow 31400:31409/tcp",
    "If your router has a 'full-cone NAT' or similar setting, check it is not rewriting traffic.":
      "Nếu router có tùy chọn 'full-cone NAT' hoặc tương tự, kiểm tra để chắc nó không ghi đè lưu lượng mạng.",
    "Remove unused Docker images: sudo docker image prune  (keeps images in use)":
      "Xóa các Docker image không dùng: sudo docker image prune  (image đang dùng được giữ lại)",
    "Give the node 10 to 15 minutes; a short lag after a restart is normal.":
      "Chờ node 10 đến 15 phút; chậm một chút sau khi khởi động lại là bình thường.",
    "If the lag keeps growing, restart the node's container: sudo docker restart <container name>":
      "Nếu độ trễ tiếp tục tăng, khởi động lại container của node: sudo docker restart <container name>",
    "Check that the clock is set automatically: timedatectl. A wrong clock stops syncing.":
      "Kiểm tra thời gian hệ thống có được đặt tự động không: timedatectl. Sai giờ sẽ làm node ngừng đồng bộ.",
    "Make sure the disk is not full: df -h": "Đảm bảo ổ đĩa chưa đầy: df -h",
    "Optional: turn on Horizon in the node's settings for exact ledger readings.":
      "Tùy chọn: bật Horizon trong cấu hình node để có số ledger chính xác.",
    "Update the node's container to the latest Pi Node release: the Pi network runs a newer protocol than this node supports, so the node can no longer follow it.":
      "Cập nhật container của node lên bản Pi Node mới nhất: mạng Pi đang chạy protocol mới hơn mức node này hỗ trợ, nên node không còn theo kịp mạng.",
    "Optional: the history archive is off, unreachable or no longer publishing; this does not affect rewards.":
      "Tùy chọn: History archive đang tắt, không truy cập được hoặc đã ngừng publish; việc này không ảnh hưởng đến phần thưởng.",
    "Optional: if it says 'Not publishing', restarting the node's container usually brings it back within one checkpoint (64 ledgers).":
      "Tùy chọn: nếu hiện 'Ngừng publish', khởi động lại container của node thường giúp khôi phục trong vòng một checkpoint (64 ledger).",
    "On the node, run: sudo docker ps -a  (is the Pi Node container listed and Up?)":
      "Trên node, chạy: sudo docker ps -a  (container Pi Node có trong danh sách và đang Up không?)",
    "Start it again: sudo docker start <container name>": "Khởi động lại container: sudo docker start <container name>",
    "Read why it stopped: sudo docker logs --tail 50 <container name>": "Xem lý do container dừng: sudo docker logs --tail 50 <container name>",
    "If it was killed for memory, give the machine more RAM or swap.": "Nếu bị kill vì thiếu bộ nhớ, hãy tăng RAM hoặc swap cho máy.",
    "The container restarted several times or reports unhealthy. Read the cause: sudo docker logs --tail 100 <container name>":
      "Container đã khởi động lại nhiều lần hoặc báo unhealthy. Xem nguyên nhân: sudo docker logs --tail 100 <container name>",
    "Check disk space and memory; both are common causes of restarts.":
      "Kiểm tra dung lượng ổ đĩa và bộ nhớ; đây là hai nguyên nhân thường gặp khiến container khởi động lại.",
    "Node Doctor's helper on the node is not delivering data. Check it: systemctl status node-doctor-collect.timer":
      "Helper của Node Doctor trên node không gửi dữ liệu. Kiểm tra: systemctl status node-doctor-collect.timer",
    "See what Node Doctor itself reports: sudo node-doctor report": "Xem Node Doctor tự báo cáo gì: sudo node-doctor report",
    "Some validators your node listens to are missing or slow. Ledgers still close and this usually passes by itself.":
      "Một số validator mà node đang lắng nghe bị thiếu hoặc chậm. Ledger vẫn được đóng và tình trạng này thường tự hết.",
    "If the Pi mainnet check is OK, the network is moving and the problem is on this node: check its internet connection and its peer connections.":
      "Nếu mục Pi mainnet vẫn OK thì mạng vẫn chạy và vấn đề nằm ở node này: kiểm tra kết nối internet và kết nối peer của node.",
    "If it has not recovered after 15 minutes, restart the node's container: sudo docker restart <container name>":
      "Nếu sau 15 phút vẫn chưa phục hồi, khởi động lại container của node: sudo docker restart <container name>",
    "Disk is filling up. See what uses space: sudo du -xh --max-depth=1 / | sort -h | tail":
      "Ổ đĩa đang đầy dần. Xem thư mục nào chiếm dung lượng: sudo du -xh --max-depth=1 / | sort -h | tail",
    "Disk is almost full; the node can stop or corrupt its database. Free space now.":
      "Ổ đĩa gần đầy; node có thể dừng hoặc hỏng database. Hãy giải phóng dung lượng ngay.",
    "Consider a larger disk for the node's data folder.": "Cân nhắc dùng ổ đĩa lớn hơn cho thư mục dữ liệu của node.",
    "If your internet provider does not allow incoming connections, choose \"Not expected\" in Settings › Monitoring › Incoming connections.":
      "Nếu nhà mạng không cho phép kết nối inbound, chọn \"Không\" trong Cài đặt › Giám sát › Kết nối inbound.",
    "Turn on automatic time: sudo timedatectl set-ntp true": "Bật đồng bộ thời gian tự động: sudo timedatectl set-ntp true",
    "Check it worked: timedatectl  (look for 'System clock synchronized: yes')":
      "Kiểm tra lại: timedatectl  (tìm dòng 'System clock synchronized: yes')",
    "Check that the node is running on its computer: sudo docker ps on a Linux node, or look in Pi Desktop.":
      "Kiểm tra node có đang chạy trên máy của nó không: sudo docker ps trên node Linux, hoặc xem trong Pi Desktop.",
    "In Settings › Node, set Node address to that computer's local IP address (for example 192.168.1.20). 127.0.0.1 and host.docker.internal only work when the node runs on this computer.":
      "Trong Cài đặt › Node, nhập Địa chỉ node là IP nội bộ của máy đó (ví dụ 192.168.1.20). 127.0.0.1 và host.docker.internal chỉ dùng được khi node chạy trên chính máy này.",
    "Press Save, then Check now. No restart is needed.": "Bấm Lưu, rồi bấm Kiểm tra. Không cần khởi động lại.",
    "If the node is on another computer, allow TCP ports 31401 to 31403 in that computer's firewall.":
      "Nếu node nằm trên máy khác, hãy mở các cổng TCP 31401 đến 31403 trên firewall của máy đó.",
    "Do not restart the node: it is waiting with every other node and continues by itself when the network does.":
      "Đừng khởi động lại node: node đang chờ cùng tất cả node khác và sẽ tự chạy tiếp khi mạng hoạt động lại.",
    "Nothing needs fixing on your side. This panel returns to normal when ledgers close again.":
      "Bạn không cần sửa gì. Bảng này sẽ trở lại bình thường khi ledger được đóng tiếp.",
    "The whole Pi network has stopped closing ledgers for a moment. Your node is waiting with everyone else; this is not a problem on your side.":
      "Toàn mạng Pi đang tạm ngừng đóng ledger. Node của bạn đang chờ cùng mọi node khác; đây không phải lỗi phía bạn.",
    // check details (nodedoctor/checks.py, system.py)
    "Not configured.": "Chưa cấu hình.", "Not reachable": "Không truy cập được", "No answer": "Không có phản hồi", "Answered, but reported no ledger.": "Có phản hồi nhưng không trả về ledger.",
    "Public API reported no ledger.": "API công khai không trả về ledger.",
    "The node reported no ledger, so it is offline or still starting.": "Node không trả về ledger: node đang offline hoặc vẫn đang khởi động.",
    "No public reference to compare with.": "Không có ledger tham chiếu của mạng để so sánh.",
    "The node hears no validators yet.": "Node chưa nghe được validator nào.",
    "No peer connections. The node cannot talk to the network.": "Không có kết nối peer. Node không liên lạc được với mạng.",
    "System clock is synced (NTP).": "Thời gian hệ thống đã đồng bộ (NTP).",
    "System clock is not synced. A drifting clock can stop the node from agreeing with the network; enable NTP (timedatectl set-ntp true).":
      "Thời gian hệ thống chưa đồng bộ. Lệch giờ có thể khiến node không đồng thuận được với mạng; hãy bật NTP (timedatectl set-ntp true).",
    "Docker is not available to the helper.": "Helper không truy cập được Docker.",
    "No Pi Node container found. Set CONTAINER_NAME in /etc/node-doctor/node-doctor.env.":
      "Không tìm thấy container Pi Node. Đặt CONTAINER_NAME trong /etc/node-doctor/node-doctor.env.",
    "Container not found.": "Không tìm thấy container.",
    "The node did not answer on its local admin port.": "Node không phản hồi trên cổng admin nội bộ.",
    // messages from the server
    "Save an alert link first.": "Hãy lưu URL cảnh báo trước.", "Sent. Check your phone.": "Đã gửi. Hãy kiểm tra điện thoại.",
    "Could not send. Check the link (Telegram needs ?chat_id=...) and this machine's internet access.":
      "Không gửi được. Kiểm tra URL (Telegram cần ?chat_id=...) và kết nối internet của máy này.",
    "Could not start the update on the node.": "Không bắt đầu được việc cập nhật trên node.",
    "Enter the Node address (the Linux node's IP) too. The token is only used to talk to the agent on that machine.":
      "Hãy nhập cả Địa chỉ node (IP của node Linux). Token chỉ dùng để kết nối với agent trên máy đó.",
    "No node address is set. Open Settings.": "Chưa có địa chỉ node. Hãy mở Cài đặt.",
    "Node address must be an IP address or a host name, e.g. 192.168.1.20": "Địa chỉ node phải là địa chỉ IP hoặc host name, ví dụ 192.168.1.20",
    "Agent address: the node's IP, e.g. 192.168.1.20 (port 18432 is added for you)": "Địa chỉ agent: IP của node, ví dụ 192.168.1.20 (cổng 18432 được tự thêm)",
    "Alert link must start with https://": "URL cảnh báo phải bắt đầu bằng https://",
    "Telegram link: add ?chat_id=YOUR_CHAT_ID after /sendMessage": "URL Telegram: thêm ?chat_id=YOUR_CHAT_ID sau /sendMessage",
    "Grafana link: a web address such as http://<node IP>:3000": "URL Grafana: một địa chỉ web như http://<node IP>:3000",
    "Node name: up to 40 characters": "Tên node: tối đa 40 ký tự",
    "SSH login: user@address or an ssh alias, e.g. kenneth@192.168.1.20": "Tài khoản SSH: user@address hoặc một ssh alias, ví dụ kenneth@192.168.1.20",
    "Container name: letters, digits, dot, dash or underscore": "Tên container: chỉ gồm chữ, số, dấu chấm, gạch ngang hoặc gạch dưới",
    "Enter the node's address, e.g. 192.168.1.20": "Nhập địa chỉ của node, ví dụ 192.168.1.20",
    "Paste the node's AGENT_TOKEN (from /etc/node-doctor/node-doctor.env on that node)": "Dán AGENT_TOKEN của node (trong /etc/node-doctor/node-doctor.env trên node đó)",
    "That node is already in the list": "Node này đã có trong danh sách", "No answer in time.": "Không phản hồi kịp thời.",
    "Could not save.": "Không lưu được.",

    "Not available yet. Install the Node Doctor agent on your Linux node, then click Connect to your Linux node (or Settings › Linux node agent).":
      "Chưa có dữ liệu. Hãy cài agent Node Doctor trên node Linux, rồi bấm Kết nối tới node Linux (hoặc Cài đặt › Agent của node Linux).",
    "Host facts are switched off (HOST_STATS).": "Thông tin máy chủ đang tắt (HOST_STATS).",
    "The agent sent no host facts.": "Agent không gửi thông tin máy chủ.",
    // Network and Terminal dialogs
    "ledger every": "chu kỳ ledger", "transactions": "giao dịch", "operations": "operation", "ledger capacity": "dung lượng ledger",
    "fees": "phí", "validators": "validator", "this node": "node này", "wider quorum": "quorum mở rộng",
    "smart contracts": "smart contract", "ledger apply": "apply ledger", "history archive": "History archive",
    "peer traffic": "lưu lượng peer", "connected": "đã kết nối", "versions": "phiên bản", "quality": "chất lượng",
    "core state": "trạng thái core", "all groups overlap (safe)": "mọi nhóm đều giao nhau (an toàn)",
    "groups do not overlap": "các nhóm không giao nhau", "node unreachable": "không kết nối được node", "not scanned": "chưa quét",
    "Connect the Node Doctor agent on your Linux node (Settings) to see consensus details.":
      "Kết nối agent Node Doctor trên node Linux (trong Cài đặt) để xem chi tiết consensus.",
    "Connect the Node Doctor agent on your Linux node (Settings) to see peer details.":
      "Kết nối agent Node Doctor trên node Linux (trong Cài đặt) để xem chi tiết peer.",
    "Not available yet (node container not running, or CORE_PEERS=off).": "Chưa có dữ liệu (container của node không chạy, hoặc CORE_PEERS=off).",
    "Using the node address. Set your SSH login in Settings (e.g. you@192.168.1.20). Open in Terminal works on macOS and most Linux desktops; on Windows, copy the command into PowerShell.":
      "Đang dùng địa chỉ node. Hãy đặt Tài khoản SSH trong Cài đặt (ví dụ you@192.168.1.20). Nút Mở trong Terminal dùng được trên macOS và phần lớn Linux desktop; trên Windows, hãy sao chép lệnh vào PowerShell.",
    "Open in Terminal works on macOS and most Linux desktops; on Windows, copy the command into PowerShell.":
      "Nút Mở trong Terminal dùng được trên macOS và phần lớn Linux desktop; trên Windows, hãy sao chép lệnh vào PowerShell.",
    "Latest pi-node status report": "Báo cáo pi-node status mới nhất",
    "App report to include with your feedback": "Báo cáo của ứng dụng để gửi kèm phản hồi",
    "The agent refused the token.": "Agent từ chối token.",
    "Not found: that node runs a Node Doctor older than 0.7.0.": "Không tìm thấy: node đó đang chạy Node Doctor cũ hơn 0.7.0.",
  };

  // Text with numbers in it. Each pattern must match the whole (trimmed) text.
  const RULES = [
    [/^· ledger ([\d,.]+)$/, "· ledger $1"],
    [/^max (\d+)$/, "tối đa $1"],
    [/^([\d.]+) per ledger$/, "$1 mỗi ledger"],
    [/^([\d.]+) per second$/, "$1 mỗi giây"],
    [/^(\d+) failed$/, "$1 lỗi"],
    [/^(\d+)% used(?: \(room for ([\d,.]+) operations per ledger\))?$/, (m, a, b) => `đã dùng ${a}%${b ? ` (còn chỗ cho ${b} operation mỗi ledger)` : ""}`],
    [/^([\d.e-]+) Pi per operation$/, "$1 Pi mỗi operation"],
    [/^reserve ([\d.]+) Pi$/, "reserve $1 Pi"],
    [/^· read (\S+) ago$/, "· đọc $1 trước"],
    [/^· (\S+) ago, refreshed every minute$/, "· $1 trước, làm mới mỗi phút"],
    [/^· (\S+) ago, refreshed every 5 min$/, "· $1 trước, làm mới mỗi 5 phút"],
    [/^(\d+) missing$/, "$1 thiếu"],
    [/^(\d+) delayed$/, "$1 chậm"],
    [/^(\d+) disagreeing$/, "$1 không đồng thuận"],
    [/^stops if (\d+) fail$/, "dừng nếu $1 validator lỗi"],
    [/^(\d+) ms behind the validators$/, "trễ $1 ms so với validator"],
    [/^node supports (\d+)$/, "node hỗ trợ $1"],
    [/^network runs (\d+)$/, "mạng đang chạy $1"],
    [/^at most (\d+) contract transactions? per ledger$/, "tối đa $1 giao dịch contract mỗi ledger"],
    [/^([\d.]+) ms typical$/, "thường $1 ms"],
    [/^([\d.]+) ms slowest 1%$/, "1% chậm nhất $1 ms"],
    [/^([\d,.]+) checkpoints published$/, "đã publish $1 checkpoint"],
    [/^([^·]+\/s) in$/, "$1 vào"],
    [/^([^·]+\/s) out$/, "$1 ra"],
    [/^longest connection ([^·]+)$/, "kết nối lâu nhất $1"],
    [/^typical delay (\d+) ms$/, "độ trễ thường gặp $1 ms"],
    [/^(\d+) peers · (\d+) incoming, (\d+) outgoing$/, "$1 peer · $2 inbound, $3 outbound"],
    [/^(\d+) incoming, (\d+) outgoing \((\d+) more connecting\)\.$/, "$1 inbound, $2 outbound ($3 đang kết nối)."],
    [/^Operations per ledger over the last (\d+) ledgers, at most (\d+)$/, "Số operation mỗi ledger trong $1 ledger gần nhất, tối đa $2"],
    [/^ledger ([\d,.]+)$/, "ledger $1"],
    [/^([\d,.]+) transactions?$/, "$1 giao dịch"],
    [/^([\d,.]+) operations?$/, "$1 operation"],
    [/^Sync lag over the last 24 hours\. Now (\d+), peak (\d+) ledgers behind\.$/, "Độ trễ đồng bộ trong 24 giờ qua. Hiện tại $1, cao nhất chậm $2 ledger."],
    [/^(\d+) (open|closed)$/, (m, a, b) => `${a} ${b === "open" ? "mở" : "đóng"}`],
    [/^(\d+) \(= mainnet\)$/, "$1 (= mainnet)"],
    [/^Core ledger ([\d,]+)(?:, ingested ([\d,]+))?$/, (m, a, b) => `Ledger của core ${a}${b ? `, đã ingest ${b}` : ""}`],
    [/^Network ledger ([\d,]+)$/, "Ledger của mạng $1"],
    [/^Last checkpoint ([\d,]+)$/, "Checkpoint mới nhất $1"],
    [/^(\S+) running(?:, restarted (\d+) times?)?(?:, (\d+) error lines? in 10 min)?(?:; (\d+) services up)?\.$/,
      (m, a, r, e, sv) => `${a} đang chạy${r ? `, đã khởi động lại ${r} lần` : ""}${e ? `, ${e} dòng lỗi trong 10 phút` : ""}${sv ? `; ${sv} service đang chạy` : ""}.`],
    [/^Can't reach it \((\w+)\)\.$/, "Không kết nối được ($1)."],
    [/^Version (\S+)\. Could not check for a newer one \(offline, or UPDATE_CHECK=off\)\.$/, "Phiên bản $1. Chưa kiểm tra được bản mới (offline, hoặc UPDATE_CHECK=off)."],
    // 0.9.2: quorum changes
    [/^none since ([^·]+)$/, "chưa có, theo dõi từ $1"],
    [/^quorum set: other validators, still (\d+)$/, "quorum set: đổi validator, vẫn là $1"],
    [/^quorum set: (\d+) → (\d+) validators(?: \(stops if (\d+) fail\))?$/, (m, a, b, f) => `quorum set: ${a} → ${b} validator${f ? ` (dừng nếu ${f} validator lỗi)` : ""}`],
    [/^wider quorum: (\d+) → (\d+) nodes$/, "quorum mở rộng: $1 → $2 node"],
    // 0.9.1: Trends
    [/^load \((\d+) cores?\)$/, "tải ($1 core)"],
    [/^(Memory|Swap) use is rising about ([\d.]+) points a day\.$/, (m, a, b) => `Mức dùng ${a === "Memory" ? "RAM" : "swap"} đang tăng khoảng ${b} điểm phần trăm mỗi ngày.`],
    [/^(load|memory|swap|container CPU|container memory): now (\S+), average (\S+), peak (\S+)$/,
      (m, a, b, c, d) => `${tr(a)}: hiện tại ${b}, trung bình ${c}, cao nhất ${d}`],
    // 0.9.0. A replacement may be a function; tr() translates a part that is itself listed.
    [/^uptime ([\d.]+)% of 24 h$/, "uptime $1% trong 24 giờ"],
    [/^uptime ([\d.]+)% since monitoring started$/, "uptime $1% từ lúc bắt đầu giám sát"],
    [/^· last check (.+)$/, "· kiểm tra lúc $1"],
    [/^([\d.]+) (s|min|h)$/, (m) => D(m)],
    [/^failing ([^·]+)$/, (m, a) => `lỗi ${D(a)}`],
    [/^warnings ([\d.]+ \w+)( \(.+\))?$/, (m, a, b) => `cảnh báo ${D(a)}${b || ""}`],
    [/^warn ([\d.]+ \w+)$/, (m, a) => `cảnh báo ${D(a)}`],
    [/^([^·]+) down$/, (m, a) => `down ${D(a)}`],
    [/^monitored ([^·]+)$/, (m, a) => `giám sát ${D(a)}`],
    [/^([^·]+) marked as false alarm$/, (m, a) => `${D(a)} đánh dấu báo động giả`],
    [/^(\d+) network stalls?$/, "$1 lần mạng tạm ngưng"],
    [/^Mostly: ([^·]+)$/, "Chủ yếu: $1"],
    [/^([^·]+), still going$/, (m, a) => `${D(a)}, vẫn đang diễn ra`],
    [/^(.+) at least \(monitoring stopped\)$/, (m, a) => `ít nhất ${D(a)} (đã ngừng giám sát)`],
    [/^latest (\d+) of (\d+)$/, "$1/$2 gần nhất"],
    [/^(.+): not monitored$/, "$1: không giám sát"],
    [/^(.+): (\S+) without a failure, (.+), monitored (.+)$/, (m, a, b, c, d) => `${a}: ${b} không lỗi, ${tr(c)}, giám sát ${D(d)}`],
    [/^Remove (.+)$/, "Xóa $1"],
    [/^Open in your browser: (.+)$/, "Mở trong trình duyệt: $1"],
    [/^This window can't open your browser\. Link copied: paste it in your web browser\. \((.+)\)$/,
      "Cửa sổ này không mở được trình duyệt. Đã sao chép URL: hãy dán vào trình duyệt web. ($1)"],
    // doctor summaries
    [/^Your node looks healthy \(score (\d+)\)\. A few optional extras are listed below\.$/, "Node của bạn ổn định (điểm $1). Bên dưới là vài mục tùy chọn."],
    [/^Your node looks healthy \(score (\d+)\)\. Nothing to do right now\.$/, "Node của bạn ổn định (điểm $1). Hiện không cần làm gì."],
    [/^Score (\d+)\. Needs attention: (.+)\.$/, (m, a, b) => `Điểm ${a}. Cần xem: ${b.split(", ").map(tr).join(", ")}.`],
    [/^Node Doctor can't reach your node at (.+)\. This is usually a wrong Node address or a stopped node, not a problem with the node itself\.$/,
      "Node Doctor không kết nối được tới node tại $1. Nguyên nhân thường là sai Địa chỉ node hoặc node đang dừng, không phải lỗi của chính node."],
    // check details
    [/^(.+) \((\w+)\)\. Horizon is optional; enable it for the most accurate sync check\.$/, (m, a, b) => `${tr(a)} (${b}). Horizon là tùy chọn; hãy bật để kiểm tra đồng bộ chính xác nhất.`],
    [/^(Not reachable|No answer) \((\w+)\)\.$/, (m, a, b) => `${tr(a)} (${b}).`],
    [/^The network runs protocol (\d+), but this node only supports up to (\d+)\. Update the node's container to the latest release\.$/,
      "Mạng đang chạy protocol $1, nhưng node này chỉ hỗ trợ tối đa $2. Hãy cập nhật container của node lên bản mới nhất."],
    [/^Port (\d+) is accepting connections\.$/, "Cổng $1 đang nhận kết nối."],
    [/^Port (\d+) is closed\. The node cannot talk to other nodes; check that the node is running and the port is open on your router\.$/,
      "Cổng $1 đang đóng. Node không liên lạc được với các node khác; kiểm tra node có đang chạy và cổng đã mở trên router chưa."],
    [/^Could not reach the public network API \((\w+)\); sync lag cannot be measured right now\.$/, "Không truy cập được API công khai của mạng ($1); hiện chưa đo được độ trễ đồng bộ."],
    [/^In sync \(([\d,]+) ledgers? behind\)\.$/, "Đã đồng bộ (chậm $1 ledger)."],
    [/^Falling behind: ([\d,]+) ledgers\.$/, "Đang chậm dần: $1 ledger."],
    [/^Out of sync: ([\d,]+) ledgers behind\.$/, "Mất đồng bộ: chậm $1 ledger."],
    [/^Can't reach your node at (.+)\. Check that the node is running and that Node address in the app's settings points at the computer running it\.$/,
      "Không kết nối được tới node tại $1. Kiểm tra node có đang chạy và Địa chỉ node trong Cài đặt có trỏ đúng máy chạy node không."],
    [/^No answer on port (\d+) at (.+)\.$/, "Không có phản hồi trên cổng $1 tại $2."],
    [/^The whole Pi network has not closed a ledger for (\d+) min\. Your node is waiting with everyone else; this is not a problem on your side\.$/,
      "Toàn mạng Pi chưa đóng ledger nào trong $1 phút. Node của bạn đang chờ cùng mọi node khác; đây không phải lỗi phía bạn."],
    [/^Only (\d+) of (\d+) validators agree\. The network cannot close ledgers as this node sees it; if the public network is moving, check this node's connection\.$/,
      "Chỉ $1/$2 validator đồng thuận. Theo góc nhìn của node này, mạng không đóng được ledger; nếu mạng công khai vẫn chạy, hãy kiểm tra kết nối của node."],
    [/^(\d+) of (\d+) validators agree \((.+)\)\. Ledgers still close\.$/, (m, a, b, c) =>
      `${a}/${b} validator đồng thuận (${c.replace("missing", "thiếu").replace("delayed", "chậm").replace("disagreeing", "không đồng thuận")}). Ledger vẫn được đóng.`],
    [/^(\d+) of (\d+) validators agree\.$/, "$1/$2 validator đồng thuận."],
    [/^(\d+) of (\d+) validators agree, (\d+) ms behind\.$/, "$1/$2 validator đồng thuận, trễ $3 ms."],
    [/^Helper data is (\d+) min old\. Is node-doctor-collect\.timer running\?$/, "Dữ liệu từ helper đã cũ $1 phút. node-doctor-collect.timer có đang chạy không?"],
    [/^Container (\S*) is (\w+)( \(killed: out of memory\))?\.$/, (m, a, b, c) => `Container ${a} đang ở trạng thái ${b}${c ? " (bị kill: hết bộ nhớ)" : ""}.`],
    [/^Container (\S*) is running but reports unhealthy\.$/, "Container $1 đang chạy nhưng báo unhealthy."],
    [/^(\S+) is running, but inside it the (.+) (?:is|are) not running\. See the container log \(docker logs\) for the reason\.$/,
      "$1 đang chạy, nhưng bên trong $2 không chạy. Xem log của container (docker logs) để biết lý do."],
    [/^(\d+) outgoing\. Incoming not expected \(set in Settings\)\.$/, "$1 outbound. Không cần inbound (đặt trong Cài đặt)."],
    [/^(\d+) outgoing, no incoming\. Other nodes can't reach you: forward TCP 31400-31409 on your router to this machine\.$/,
      "$1 outbound, không có inbound. Các node khác không kết nối được tới bạn: hãy forward TCP 31400-31409 trên router về máy này."],
    [/^(\d+)% used on (\S+), ([\d,]+) GB free\.(.*)$/, (m, a, b, c, rest) => `Đã dùng ${a}% trên ${b}, còn ${c} GB.${rest ? " " + tr(rest.trim()) : ""}`],
    [/^At the current rate (\S+) is full in about ([\d.]+) days \((\S+) grows about ([\d.,]+ [GT]B) a day\)\.( Free space now\.)?$/,
      (m, a, b, c, d, e) => `Với tốc độ hiện tại, ${a} sẽ đầy sau khoảng ${b} ngày (${c} tăng khoảng ${d} mỗi ngày).${e ? " Hãy giải phóng dung lượng ngay." : ""}`],
    [/^Early estimate from (\d+) h of readings: (\S+) grows about ([\d.,]+ [GT]B) a day, full in about ([\d.]+) days\.( Watch it; the estimate firms up after 3 days\.)?$/,
      (m, h, p, g, d, w) => `Ước tính sớm từ ${h} giờ số liệu: ${p} tăng khoảng ${g} mỗi ngày, sẽ đầy sau khoảng ${d} ngày.${w ? " Hãy theo dõi; ước tính sẽ chắc chắn hơn sau 3 ngày." : ""}`],
    [/^Full in about ([\d.]+) days at the current rate\.$/, "Sẽ đầy sau khoảng $1 ngày với tốc độ hiện tại."],
    [/^pi-node status did not finish \((.+)\)\.$/, "pi-node status không chạy xong ($1)."],
    // server messages
    [/^The node API \(Horizon, port 31401\) did not answer \((.+)\)\.$/, "API của node (Horizon, cổng 31401) không phản hồi ($1)."],
    [/^Up to (\d+) nodes$/, "Tối đa $1 node"],
    [/^Choose one of: (.+)$/, "Chọn một trong: $1"],
    [/^(.+) must be a number$/, "$1 phải là số"],
    [/^(.+) must be between (\S+) and (\S+)$/, "$1 phải nằm trong khoảng $2 đến $3"],
    [/^No newer version to install \(published: (.+)\)\.$/, "Không có phiên bản mới hơn để cài (đã phát hành: $1)."],
    [/^(\d[\d,.]*) ledgers? behind$/, "chậm $1 ledger"],
    [/^(\d[\d,.]*) ledgers?$/, "$1 ledger"],
    [/^all (\d+) checks OK$/, "$1/$1 mục kiểm tra OK"],
    [/^(\d+) of (\d+) checks OK$/, "$1/$2 mục kiểm tra OK"],
    [/^live · next in (\d+)s$/, "live · còn $1s"],
    [/^live · (\d+)s$/, "live · $1s"],
    [/^live · every (\d+) s$/, "live · mỗi $1s"],
    [/^(\d+) incoming · (\d+) outgoing$/, "$1 inbound · $2 outbound"],
    [/^(\d+) incoming, (\d+) outgoing\.?$/, "$1 inbound, $2 outbound"],
    [/^(\d+) of (\d+) validators agree, (\d+) ms behind$/, "$1/$2 validator đồng thuận, trễ $3 ms"],
    [/^(\d+) of (\d+) agree$/, "$1/$2 đồng thuận"],
    [/^(\d+) in 10 min$/, "$1 trong 10 phút"],
    [/^([\d.]+) of (\d+) cores$/, "$1/$2 core"],
    [/^(\S+) ago$/, "$1 trước"],
    [/^(\d+)% ([\d.]+ [GMT]B) free$/, "$1% còn $2"],
    [/^clock synced \(NTP\)$/, "thời gian đã đồng bộ (NTP)"],
    [/^clock NOT synced$/, "thời gian CHƯA đồng bộ"],
    [/^up (\S.*)$/, "uptime $1"],
    [/^maintenance until (.+)$/, "bảo trì đến $1"],
    [/^On until (.+)\. Alerts are paused\.$/, "Đang bật đến $1. Cảnh báo đang tạm dừng."],
    [/^Version (\S+): up to date\.$/, "Phiên bản $1: đã là bản mới nhất."],
    [/^Version (\S+) installed\. Version (\S+) is available\.$/, "Đang dùng phiên bản $1. Đã có phiên bản $2."],
    [/^Checked at (.+)\.$/, "Kiểm tra lúc $1."],
    [/^Update now to (\S+)$/, "Cập nhật lên $1"],
    [/^Found now: (.+)\.$/, "Đã phát hiện: $1."],
    [/^ready · up to (\d+)$/, "sẵn sàng · đến $1"],
    [/^UPDATE NODE · supports only (\d+)$/, "CẦN CẬP NHẬT NODE · chỉ hỗ trợ $1"],
    [/^ufw active · node ports allowed$/, "ufw đang bật · đã mở cổng node"],
    [/^ufw active · node ports NOT allowed$/, "ufw đang bật · CHƯA mở cổng node"],
    [/^NOT in sync ✗(.*)$/, "CHƯA đồng bộ ✗$1"],
    [/^(\d+) connected$/, "$1 đã kết nối"],
    [/^Open Grafana at (.+) \(g\)$/, "Mở Grafana tại $1 (g)"],
    [/^(\d+) incoming$/, "$1 inbound"],
    [/^(\d+) outgoing$/, "$1 outbound"],
    [/^(\d+) connecting$/, "$1 đang kết nối"],
    [/^(\d+) peers$/, "$1 peer"],
    [/^(\d+) nodes?$/, "$1 node"],
    [/^(\d+) incidents?$/, "$1 sự cố"],
    [/^Agent token ends in …(\S+)\.$/, "Token agent kết thúc bằng …$1."],
    [/^Reading facts from (\S+)\.$/, "Đang lấy dữ liệu từ $1."],
    [/^Last checkpoint ([\d,]+), up to date \(([\d,]+) ledgers? behind the node\)\.$/, "Checkpoint mới nhất $1, đang cập nhật (chậm $2 ledger so với node)."],
    [/^Not publishing: last checkpoint ([\d,]+) is ([\d,]+) ledgers \((\d+) checkpoints\) behind the node\.$/, "Ngừng publish: checkpoint mới nhất $1 chậm $2 ledger ($3 checkpoint) so với node."],
  ];


  const ATTRS = ["title", "placeholder", "aria-label"];
  const SKIP = "input, textarea, pre, code, script, style, [data-i18n-skip]";
  let lang = "en";
  let observer = null;

  // Durations as app.js writes them ("4 min", "13.7 h", "30 s").
  function D(text) {
    return text.replace(/(\d) min\b/g, "$1 phút").replace(/(\d) h\b/g, "$1 giờ").replace(/(\d) s\b/g, "$1 giây");
  }
  function tr(text) { const t = one(text); return t === undefined ? text : t; }

  function one(key) {
    if (Object.prototype.hasOwnProperty.call(VI, key)) return VI[key];
    for (const [re, rep] of RULES) if (re.test(key)) return key.replace(re, rep);
    return undefined;
  }

  function translate(text) {
    const key = text.trim();
    if (!key) return null;
    let out = one(key);
    if (out === undefined && key.includes(" · ")) {
      // "all 10 checks OK · healthy 98.9% of 24 h": translate each part on its own.
      const parts = key.split(" · ").map((p) => { const t = one(p); return t === undefined ? p : t; });
      out = parts.join(" · ");
    }
    return out === undefined || out === key ? null : text.replace(key, out);
  }

  function skipped(el) { return el && el.closest && el.closest(SKIP); }

  function walk(node) {
    if (node.nodeType === Node.TEXT_NODE) {
      if (skipped(node.parentElement)) return;
      const t = translate(node.nodeValue);
      if (t !== null) node.nodeValue = t;
      return;
    }
    if (node.nodeType !== Node.ELEMENT_NODE) return;
    if (!skipped(node) || node.matches("input, textarea")) {
      for (const a of ATTRS) {
        if (!node.hasAttribute(a)) continue;
        const t = translate(node.getAttribute(a));
        if (t !== null) node.setAttribute(a, t);
      }
    }
    if (skipped(node)) return;
    for (const c of node.childNodes) walk(c);
  }

  function start() {
    walk(document.body);
    document.title = translate(document.title) || document.title;
    observer = new MutationObserver((records) => {
      for (const r of records) {
        if (r.type === "characterData") walk(r.target);
        else if (r.type === "attributes") walk(r.target);
        else for (const n of r.addedNodes) walk(n);
      }
    });
    observer.observe(document.body, { subtree: true, childList: true, characterData: true, attributes: true, attributeFilter: ATTRS });
  }

  return {
    get lang() { return lang; },
    // Returns true when the page must reload (Vietnamese back to English).
    set(next) {
      next = next === "vi" ? "vi" : "en";
      try { localStorage.setItem("nd-lang", next); } catch (e) { /* private mode */ }
      if (next === lang) return false;
      if (next === "en") return true;
      lang = "vi";
      document.documentElement.lang = "vi";
      start();
      return false;
    },
    translate,
    // For text app.js builds itself: Vietnamese only when the page is in Vietnamese.
    t(text) { return lang === "vi" ? (translate(text) || text) : text; },
    VI,
    RULES,
  };
})();
try { if (localStorage.getItem("nd-lang") === "vi") I18N.set("vi"); } catch (e) { /* private mode */ }
