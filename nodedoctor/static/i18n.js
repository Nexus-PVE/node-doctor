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
    "Network: live ledger activity and consensus (n)": "Mạng: hoạt động sổ cái và đồng thuận trực tiếp (n)",
    "Terminal: ssh to the node and pi-node status (t)": "Terminal: ssh vào node và trạng thái pi-node (t)",
    "DEMO DATA": "DỮ LIỆU MẪU", "on this node": "trên node này", "via agent": "qua agent", "this copy": "bản này",
    "Which copy of Node Doctor this page belongs to": "Trang này thuộc bản Node Doctor nào",
    "Running on the Linux node itself": "Đang chạy ngay trên node Linux",
    "Pi Desktop app reading facts from the Linux node's agent": "Ứng dụng Pi Desktop đọc dữ liệu từ agent trên node Linux",
    "Pi Desktop (SoloHost) copy: network checks only": "Bản Pi Desktop (SoloHost): chỉ kiểm tra qua mạng",
    "health": "sức khỏe", "checks": "kiểm tra", "system": "hệ thống", "sync lag · 24 h": "độ trễ đồng bộ · 24 giờ",
    "(ledgers behind mainnet, under 10 is in sync)": "(số sổ cái chậm hơn mainnet, dưới 10 là đã đồng bộ)",
    "events": "sự kiện", "ledger": "sổ cái", "container": "container", "ports 31400-31409": "cổng 31400-31409",
    "doctor": "bác sĩ", "history": "lịch sử", "nodes": "node", "network": "mạng", "terminal": "terminal",
    "settings": "cài đặt", "check now": "kiểm tra ngay", "update": "cập nhật",
    "7-day history": "7 ngày", "Ask doctor": "Hỏi bác sĩ", "Feedback": "Góp ý", "Grafana": "Grafana",
    "Read-only. Never asks for your seed phrase, passphrase or wallet keys.":
      "Chỉ đọc. Không bao giờ hỏi cụm từ bí mật, mật khẩu hay khóa ví của bạn.",
    "Open your Grafana dashboard (g)": "Mở bảng điều khiển Grafana (g)",
    "All your nodes on one page (m)": "Tất cả node của bạn trên một trang (m)",
    "Uptime for the last 7 days and the list of incidents (h)": "Thời gian hoạt động 7 ngày qua và danh sách sự cố (h)",
    "Report a problem or suggest an idea (f)": "Báo lỗi hoặc góp ý tưởng (f)",
    "Health over the last 24 hours": "Sức khỏe trong 24 giờ qua", "Sync lag over the last 24 hours": "Độ trễ đồng bộ trong 24 giờ qua",
    "A newer version is available. Open Settings to update.": "Đã có phiên bản mới hơn. Mở Cài đặt để cập nhật.",
    "Maintenance mode: alerts paused. Open Settings to end it.": "Chế độ bảo trì: đã tạm dừng cảnh báo. Mở Cài đặt để kết thúc.",
    "Connect to your Linux node": "Kết nối với node Linux của bạn",
    "Enter the address and token of the Node Doctor agent on your Linux node": "Nhập địa chỉ và token của agent Node Doctor trên node Linux",
    "Checking your node...": "Đang kiểm tra node...", "checking the node...": "đang kiểm tra node...", "connecting...": "đang kết nối...",
    "Press": "Nhấn", "or": "hoặc", "for a plain-language explanation and fix steps.": "để nhận giải thích dễ hiểu và các bước khắc phục.",
    "Uses built-in advice. Set an AI model in the settings for a fuller explanation.":
      "Dùng lời khuyên có sẵn. Đặt một mô hình AI trong cài đặt để có giải thích đầy đủ hơn.",
    "Uses the AI model you chose. Only the check results are sent.": "Dùng mô hình AI bạn đã chọn. Chỉ gửi kết quả kiểm tra.",
    "The doctor could not answer right now.": "Bác sĩ chưa trả lời được lúc này.",

    // health and checks
    "Your node is healthy": "Node của bạn khỏe", "Your node needs a look": "Node của bạn cần xem lại",
    "Your node has a problem": "Node của bạn đang gặp sự cố", "Can't reach your node": "Không kết nối được node",
    "Can't tell yet": "Chưa xác định được", "all healthy": "đều khỏe", "since monitoring started": "kể từ khi bắt đầu theo dõi",
    "Sync": "Đồng bộ", "Peer port": "Cổng peer", "Node API (Horizon)": "API node (Horizon)", "History archive": "Lưu trữ lịch sử",
    "Pi mainnet": "Pi mainnet", "Node container": "Container node", "Consensus": "Đồng thuận", "Peer connections": "Kết nối peer",
    "Disk space": "Dung lượng đĩa", "Clock sync": "Đồng bộ đồng hồ",
    "in sync": "đã đồng bộ", "in sync ✓": "đã đồng bộ ✓", "reachable": "kết nối được", "answering": "đang phản hồi",
    "running": "đang chạy", "enough space": "đủ dung lượng", "synced": "đã đồng bộ", "unreachable": "không kết nối được",
    "not answering": "không phản hồi", "not running": "không chạy", "stopped": "đã dừng", "unknown": "không rõ",
    "network stall": "mạng Pi tạm dừng", "waiting · Pi network paused": "đang chờ · mạng Pi tạm dừng",
    "whole network stopped closing ledgers": "toàn mạng ngừng đóng sổ cái",

    // system, ledger, container, ports panels
    "load": "tải", "mem": "ram", "swap": "swap", "disk /": "đĩa /",
    "status": "trạng thái", "this node": "node này", "mainnet": "mainnet", "behind": "chậm", "last close": "đóng gần nhất",
    "protocol": "giao thức", "upgrade": "nâng cấp", "ingest lag": "độ trễ nạp", "core": "core", "horizon": "horizon",
    "name": "tên", "state": "trạng thái", "up": "đã chạy", "restarts": "khởi động lại", "cpu": "cpu", "errors": "lỗi", "image": "image",
    "open": "mở", "closed": "đóng", "peer": "peer", "history archive": "lưu trữ lịch sử",
    "Open = accepts a connection from this app. Ports 31401-31403 are the ones the node uses.":
      "Mở = nhận kết nối từ ứng dụng này. Cổng 31401-31403 là các cổng node sử dụng.",
    "No changes in the last 24 h.": "Không có thay đổi trong 24 giờ qua.", "No data yet.": "Chưa có dữ liệu.",
    "no data": "không có dữ liệu", "no data yet": "chưa có dữ liệu", "node unreachable": "không kết nối được node",
    "not scanned": "chưa quét", "not recorded": "chưa ghi nhận", "not monitored": "không theo dõi",
    "ufw installed but inactive": "ufw đã cài nhưng chưa bật",

    // dialogs: buttons and common words
    ". Kept on this machine only, never shown again.": ". Chỉ lưu trên máy này, không bao giờ hiện lại.",
    "On that node:": "Trên node đó:", "Ports 31400 to 31409": "Cổng 31400 đến 31409", "what is wrong": "vấn đề là gì",
    "Close": "Đóng", "Save": "Lưu", "Cancel": "Hủy", "Copy": "Sao chép", "Copy report": "Sao chép báo cáo",
    "Report copied.": "Đã sao chép báo cáo.", "Open in Terminal": "Mở trong Terminal", "remove": "xóa",
    "Nodes": "Các node", "History": "Lịch sử", "Incidents": "Sự cố",
    "uptime by day": "thời gian hoạt động theo ngày", "share of checks without a failure": "tỷ lệ lần kiểm tra không lỗi",
    "incidents": "sự cố", "started": "bắt đầu", "lasted": "kéo dài", "cause": "nguyên nhân", "what failed": "lỗi gì",
    "your node": "node của bạn", "Pi network": "mạng Pi", "No incidents in the last 7 days.": "Không có sự cố trong 7 ngày qua.",
    "Kept on this machine for 7 days.": "Lưu trên máy này 7 ngày.",
    "From the node itself, kept there for 7 days.": "Lấy từ chính node, được lưu ở đó 7 ngày.",
    "Not enough data yet. Check back in a few minutes.": "Chưa đủ dữ liệu. Vui lòng quay lại sau vài phút.",
    "Time when Node Doctor itself was not running is shown as not monitored, never as healthy. A stall of the whole Pi network is not counted against your node.":
      "Thời gian Node Doctor không chạy được ghi là không theo dõi, không bao giờ tính là khỏe. Khi cả mạng Pi tạm dừng, node của bạn không bị tính lỗi.",
    "activity": "hoạt động", "consensus": "đồng thuận", "peers": "peer", "peers in/out": "peer vào/ra", "score": "điểm",
    "checked": "đã kiểm tra", "node": "node", "Address": "Địa chỉ", "Name": "Tên", "Add node": "Thêm node", "add a node": "thêm node",
    "This node": "Node này", "e.g. backup-node": "ví dụ: node-du-phong",
    "The other node's IP. Port 18432 (its agent) is added for you.": "IP của node kia. Cổng 18432 (agent của node đó) được thêm tự động.",
    "This node and every node you add. Each extra node runs Linux Node Doctor in agent mode; this page asks its agent with the node's token. Refreshed every 10 seconds.":
      "Node này và mọi node bạn thêm. Mỗi node thêm vào chạy Linux Node Doctor ở chế độ agent; trang này hỏi agent bằng token của node đó. Làm mới mỗi 10 giây.",
    "What your own node sees on the network right now. Counts and times only; no accounts or transaction contents are read.":
      "Những gì node của bạn thấy trên mạng lúc này. Chỉ có số lượng và thời gian; không đọc tài khoản hay nội dung giao dịch.",
    "Operations per ledger": "Số thao tác mỗi sổ cái", "operations per ledger, last": "số thao tác mỗi sổ cái,", "5 min": "5 phút",
    "peer details": "chi tiết peer", "pi-node status": "trạng thái pi-node", "Latest pi-node status report": "Báo cáo trạng thái pi-node mới nhất",
    "Node Doctor never runs commands for you. This opens your own terminal with your own SSH keys.":
      "Node Doctor không bao giờ tự chạy lệnh thay bạn. Nút này mở terminal của bạn với khóa SSH của chính bạn.",
    "Report a problem": "Báo lỗi", "Install problem": "Lỗi cài đặt", "Suggest an idea": "Góp ý tưởng", "app report": "báo cáo ứng dụng",
    "App report to include with your feedback": "Báo cáo ứng dụng kèm theo góp ý",
    "versions and check results; addresses are masked, no tokens": "phiên bản và kết quả kiểm tra; địa chỉ được che, không có token",
    "Tell us what is hard, broken or missing. Node Doctor sends nothing by itself: you choose what to post, on the project's public GitHub page.":
      "Hãy cho chúng tôi biết điều gì khó dùng, bị lỗi hoặc còn thiếu. Node Doctor không tự gửi gì: bạn chọn nội dung đăng lên trang GitHub công khai của dự án.",
    "The buttons open GitHub in your browser with the report filled in. You need a free GitHub account. Never post your agent token, wallet phrase or node seed.":
      "Các nút mở GitHub trong trình duyệt với báo cáo đã điền sẵn. Bạn cần tài khoản GitHub miễn phí. Không bao giờ đăng token agent, cụm từ ví hay seed của node.",

    // Settings
    "Settings sections": "Các mục cài đặt", "Node": "Node", "Monitoring": "Theo dõi", "Alerts": "Cảnh báo",
    "Appearance": "Giao diện", "Update": "Cập nhật",
    "Tell Node Doctor about your Linux node. Saved on this machine only.": "Cho Node Doctor biết về node Linux của bạn. Chỉ lưu trên máy này.",
    "Node name": "Tên node", "Shown in the top bar. Handy if you run more than one node.": "Hiện trên thanh trên cùng. Tiện khi bạn chạy nhiều node.",
    "Node address": "Địa chỉ node",
    "IP or host name of the machine running the node. 127.0.0.1 if it is this machine.": "IP hoặc tên máy đang chạy node. 127.0.0.1 nếu là máy này.",
    "Leave empty to use the agent's address.": "Để trống để dùng địa chỉ của agent.",
    "Linux node agent": "Agent trên node Linux", "empty = Node address, port 18432": "để trống = địa chỉ node, cổng 18432",
    "Usually leave empty: with a token, Node Doctor talks to the agent at the Node address on port 18432. Fill in only if the agent is elsewhere (an IP is enough).":
      "Thường để trống: khi có token, Node Doctor nói chuyện với agent tại địa chỉ node, cổng 18432. Chỉ điền nếu agent ở nơi khác (chỉ cần IP).",
    "Agent token": "Token agent", "Paste the token the installer printed.": "Dán token mà trình cài đặt đã in ra.",
    "Token saved and hidden. Leave the field as it is to keep it, paste a new token to replace it, or type - to remove it.":
      "Token đã lưu và được ẩn. Để nguyên ô để giữ, dán token mới để thay, hoặc gõ - để xóa.",
    "Node container": "Container node", "auto-detect": "tự phát hiện",
    "Docker container name, e.g. mainnet. Empty = find the pi-node container automatically.":
      "Tên container Docker, ví dụ mainnet. Để trống = tự tìm container pi-node.",
    "SSH login": "Đăng nhập SSH", "user@192.168.1.20 or an ssh alias": "user@192.168.1.20 hoặc một alias ssh",
    "Used by the Terminal button. Empty = the node address. An alias from your ~/.ssh/config works too.":
      "Dùng cho nút Terminal. Để trống = địa chỉ node. Alias trong ~/.ssh/config cũng dùng được.",
    "Check every": "Kiểm tra mỗi", "3 seconds (live)": "3 giây (trực tiếp)", "30 seconds": "30 giây", "1 minute": "1 phút", "5 minutes": "5 phút",
    "3 seconds checks your node almost continuously. The public Pi network is still asked only every 10 s, and history keeps one sample per 15 s.":
      "3 giây là kiểm tra node gần như liên tục. Mạng Pi công khai vẫn chỉ được hỏi mỗi 10 giây, và lịch sử giữ một mẫu mỗi 15 giây.",
    "Incoming connections": "Kết nối đến", "Expected (ports 31400-31409 forwarded)": "Có (đã mở cổng 31400-31409)",
    "Not expected (no port forwarding / CGNAT)": "Không (không mở cổng / CGNAT)",
    "If your internet provider does not allow incoming connections, choose \"Not expected\" to stop that warning.":
      "Nếu nhà mạng không cho phép kết nối đến, chọn \"Không\" để tắt cảnh báo đó.",
    "Disk warning at": "Cảnh báo đĩa khi", "75% used": "dùng 75%", "80% used": "dùng 80%", "85% used": "dùng 85%", "90% used": "dùng 90%",
    "Grafana link": "Liên kết Grafana", "found by itself (leave empty)": "tự tìm (để trống)",
    "Leave empty: when Grafana answers on port 3000 of the Node address, the Grafana button at the bottom of the page appears by itself.":
      "Để trống: khi Grafana phản hồi ở cổng 3000 của địa chỉ node, nút Grafana ở cuối trang tự xuất hiện.",
    "Fill in only for Grafana somewhere else.": "Chỉ điền khi Grafana ở nơi khác.",
    "Not found on port 3000 of the Node address right now.": "Hiện chưa thấy Grafana ở cổng 3000 của địa chỉ node.",
    "Maintenance mode": "Chế độ bảo trì", "Off.": "Tắt.", "How long": "Bao lâu", "30 minutes": "30 phút", "1 hour": "1 giờ",
    "4 hours": "4 giờ", "24 hours": "24 giờ", "Until I end it": "Đến khi tôi tắt", "Start maintenance": "Bắt đầu bảo trì",
    "End maintenance": "Kết thúc bảo trì", "On until you end it. Alerts are paused.": "Đang bật đến khi bạn tắt. Cảnh báo đã tạm dừng.",
    "Pauses down/recovered alerts while you work on the node. Checks keep running and stay visible, but this time is not counted in uptime or incidents.":
      "Tạm dừng cảnh báo sập/phục hồi khi bạn làm việc trên node. Việc kiểm tra vẫn chạy và vẫn hiển thị, nhưng khoảng thời gian này không tính vào thời gian hoạt động hay sự cố.",
    "Could not change it.": "Không thay đổi được.",
    "Alert link": "Liên kết cảnh báo",
    "Optional. Phone alerts when the node goes down and recovers: an ntfy topic (https://ntfy.sh/your-topic), a Telegram bot link (https://api.telegram.org/bot<token>/sendMessage?chat_id=<id>), or a Discord or Slack webhook.":
      "Không bắt buộc. Cảnh báo về điện thoại khi node sập và khi phục hồi: một chủ đề ntfy (https://ntfy.sh/your-topic), một liên kết bot Telegram (https://api.telegram.org/bot<token>/sendMessage?chat_id=<id>), hoặc webhook Discord hay Slack.",
    "Link saved and hidden. Leave the field as it is to keep it, paste a new link to replace it, or type - to remove it.":
      "Liên kết đã lưu và được ẩn. Để nguyên ô để giữ, dán liên kết mới để thay, hoặc gõ - để xóa.",
    "Weekly summary": "Tóm tắt hằng tuần", "Off": "Tắt", "On: Monday 09:00 to the alert link": "Bật: thứ Hai 09:00 gửi tới liên kết cảnh báo",
    "Uptime, problems and Pi network pauses of the last 7 days. Uses this machine's clock.":
      "Thời gian hoạt động, sự cố và các lần mạng Pi tạm dừng trong 7 ngày qua. Dùng đồng hồ của máy này.",
    "Send test alert": "Gửi cảnh báo thử", "Tests the saved link. Press Save first if you just changed it.":
      "Thử liên kết đã lưu. Nếu vừa thay đổi, hãy nhấn Lưu trước.",
    "Theme": "Chủ đề", "Default (dark teal)": "Mặc định (xanh mòng két tối)", "Dracula": "Dracula", "Gruvbox": "Gruvbox", "Nord": "Nord",
    "Green screen": "Màn hình xanh lá", "Paper (light)": "Giấy (sáng)",
    "Colours. Previewed as you choose; kept when you press Save.": "Màu sắc. Xem trước khi bạn chọn; được giữ khi nhấn Lưu.",
    "Font": "Phông chữ", "Hermes (the theme's own font)": "Hermes (phông chữ riêng của chủ đề)",
    "System (Mac: SF Pro, Windows: Segoe UI)": "Hệ thống (Mac: SF Pro, Windows: Segoe UI)",
    "System monospace (Mac: SF Mono, Windows: Cascadia Mono)": "Hệ thống đơn cách (Mac: SF Mono, Windows: Cascadia Mono)",
    "Hermes keeps the original look. The four named fonts come with Linux Node Doctor, so they look the same on every computer.":
      "Hermes giữ giao diện gốc. Bốn phông chữ có tên đi kèm Linux Node Doctor nên trông giống nhau trên mọi máy.",
    "Language": "Ngôn ngữ", "Language of this page. Applied when you press Save.": "Ngôn ngữ của trang này. Áp dụng khi nhấn Lưu.",
    "Software update": "Cập nhật phần mềm", "Checking for a new version...": "Đang kiểm tra phiên bản mới...",
    "Automatic updates": "Tự động cập nhật", "Off: I press Update now": "Tắt: tôi tự nhấn Cập nhật ngay",
    "On: install new versions once a day": "Bật: cài phiên bản mới mỗi ngày một lần",
    "Downloads only releases published on the project's GitHub main branch. Your settings and agent token are kept.":
      "Chỉ tải bản phát hành trên nhánh main GitHub của dự án. Cài đặt và token agent của bạn được giữ nguyên.",
    "Check for updates": "Kiểm tra cập nhật", "Update now": "Cập nhật ngay", "Starting within a minute...": "Sẽ bắt đầu trong vòng một phút...",
    "Could not check right now.": "Chưa kiểm tra được lúc này.", "Could not start the update.": "Không bắt đầu cập nhật được.",
    "Could not save.": "Không lưu được.", "Could not save. Is Node Doctor still running?": "Không lưu được. Node Doctor còn chạy không?",
    "Saved.": "Đã lưu.", "could not load settings": "không tải được cài đặt",
    "Node Doctor did not answer. Retrying.": "Node Doctor không phản hồi. Đang thử lại.",
    "connection lost · retrying": "mất kết nối · đang thử lại", "check failed · retrying": "kiểm tra lỗi · đang thử lại",
    "slow answer · retrying": "phản hồi chậm · đang thử lại", "live · checking...": "trực tiếp · đang kiểm tra...",
  };

  // Text with numbers in it. Each pattern must match the whole (trimmed) text.
  const RULES = [
    [/^(\d[\d,.]*) ledgers? behind$/, "chậm $1 sổ cái"],
    [/^(\d[\d,.]*) ledgers?$/, "$1 sổ cái"],
    [/^all (\d+) checks OK$/, "cả $1 mục kiểm tra đều OK"],
    [/^(\d+) of (\d+) checks OK$/, "$1/$2 mục kiểm tra OK"],
    [/^healthy ([\d.]+)% of 24 h$/, "khỏe $1% trong 24 giờ"],
    [/^healthy ([\d.]+)% since monitoring started$/, "khỏe $1% kể từ khi bắt đầu theo dõi"],
    [/^live · next check in (\d+)s$/, "trực tiếp · còn $1 giây"],
    [/^live · (\d+)s$/, "trực tiếp · $1 giây"],
    [/^live · every (\d+) s$/, "trực tiếp · mỗi $1 giây"],
    [/^(\d+) incoming · (\d+) outgoing$/, "$1 vào · $2 ra"],
    [/^(\d+) incoming, (\d+) outgoing\.?$/, "$1 vào, $2 ra"],
    [/^(\d+) of (\d+) validators agree, (\d+) ms behind$/, "$1/$2 validator đồng thuận, chậm $3 ms"],
    [/^(\d+) of (\d+) agree$/, "$1/$2 đồng thuận"],
    [/^(\d+) in 10 min$/, "$1 trong 10 phút"],
    [/^([\d.]+) of (\d+) cores$/, "$1 / $2 lõi"],
    [/^(\S+) ago$/, "$1 trước"],
    [/^(\d+)% ([\d.]+ [GMT]B) free$/, "$1% trống $2"],
    [/^clock synced \(NTP\)$/, "đồng hồ đã đồng bộ (NTP)"],
    [/^clock NOT synced$/, "đồng hồ CHƯA đồng bộ"],
    [/^up (\S+)$/, "đã chạy $1"],
    [/^(\d+) min not healthy$/, "$1 phút lỗi"],
    [/^maintenance until (.+)$/, "bảo trì đến $1"],
    [/^On until (.+)\. Alerts are paused\.$/, "Đang bật đến $1. Cảnh báo đã tạm dừng."],
    [/^Version (\S+): up to date\.$/, "Phiên bản $1: mới nhất."],
    [/^Version (\S+) installed\. Version (\S+) is available\.$/, "Đã cài phiên bản $1. Có phiên bản $2."],
    [/^Checked at (.+)\.$/, "Đã kiểm tra lúc $1."],
    [/^Update now to (\S+)$/, "Cập nhật ngay lên $1"],
    [/^Found now: (.+)\.$/, "Đã tìm thấy: $1."],
    [/^ready · supports up to (\d+)$/, "sẵn sàng · tối đa $1"],
    [/^UPDATE NODE · supports only (\d+)$/, "CẦN CẬP NHẬT NODE · chỉ hỗ trợ $1"],
    [/^(\d+) \(= mainnet\)$/, "$1 (= mainnet)"],
    [/^(\d+) ledgers?$/, "$1 sổ cái"],
    [/^ufw active · node ports allowed$/, "ufw đang bật · cổng node được phép"],
    [/^ufw active · node ports NOT allowed$/, "ufw đang bật · cổng node KHÔNG được phép"],
    [/^NOT in sync ✗(.*)$/, "CHƯA đồng bộ ✗$1"],
    [/^(\d+) connected$/, "$1 đã kết nối"],
    [/^Open Grafana at (.+) \(g\)$/, "Mở Grafana tại $1 (g)"],
    [/^(\d+) incoming$/, "$1 vào"],
    [/^(\d+) outgoing$/, "$1 ra"],
    [/^(\d+) connecting$/, "$1 đang kết nối"],
    [/^(\d+) peers$/, "$1 peer"],
    [/^(\d+) nodes?$/, "$1 node"],
    [/^(\d+) incidents?$/, "$1 sự cố"],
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
    VI,
    RULES,
  };
})();
try { if (localStorage.getItem("nd-lang") === "vi") I18N.set("vi"); } catch (e) { /* private mode */ }
