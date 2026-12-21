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
  };

  // Text with numbers in it. Each pattern must match the whole (trimmed) text.
  const RULES = [
    [/^(\d[\d,.]*) ledgers? behind$/, "chậm $1 ledger"],
    [/^(\d[\d,.]*) ledgers?$/, "$1 ledger"],
    [/^all (\d+) checks OK$/, "$1/$1 mục kiểm tra OK"],
    [/^(\d+) of (\d+) checks OK$/, "$1/$2 mục kiểm tra OK"],
    [/^healthy ([\d.]+)% of 24 h$/, "ổn định $1% trong 24 giờ"],
    [/^healthy ([\d.]+)% since monitoring started$/, "ổn định $1% từ lúc bắt đầu giám sát"],
    [/^live · next check in (\d+)s$/, "live · còn $1s"],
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
    [/^up (\S+)$/, "uptime $1"],
    [/^(\d+) min not healthy$/, "$1 phút bất ổn"],
    [/^maintenance until (.+)$/, "bảo trì đến $1"],
    [/^On until (.+)\. Alerts are paused\.$/, "Đang bật đến $1. Cảnh báo đang tạm dừng."],
    [/^Version (\S+): up to date\.$/, "Phiên bản $1: đã là bản mới nhất."],
    [/^Version (\S+) installed\. Version (\S+) is available\.$/, "Đang dùng phiên bản $1. Đã có phiên bản $2."],
    [/^Checked at (.+)\.$/, "Kiểm tra lúc $1."],
    [/^Update now to (\S+)$/, "Cập nhật lên $1"],
    [/^Found now: (.+)\.$/, "Đã phát hiện: $1."],
    [/^ready · supports up to (\d+)$/, "sẵn sàng · tối đa $1"],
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
