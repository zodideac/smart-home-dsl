# DOMUS 2.0 · Kế hoạch Member 3 (Task C)

**Mục tiêu** — Người mới tạo được thiết bị và luật tự động hóa mà không phải nhớ DSL. Khi bảo vệ, bạn có thể mở Inspector để giải thích cách một thao tác trở thành lệnh, được kiểm tra và làm thay đổi trạng thái.

Phạm vi theo [PROJECT_SPEC.md](../PROJECT_SPEC.md#team-responsibilities-and-integration). Đây là kế hoạch đề xuất, xem cập nhật bên dưới để biết tiến độ. Mỗi ô là một mục tiêu kiểm chứng được, có thể gộp các mục liên quan trong cùng commit. Tên commit tiếng Anh là gợi ý. Ước lượng 10 buổi, mỗi buổi 2–3 giờ, chưa tính thời gian chờ tích hợp và sửa lỗi.

## Tiến độ triển khai ngày 25/12/2026

Chạy [DOMUS Studio](../README.md) từ thư mục gốc của repository trên nhánh `main`. Phiên bản đã kiểm tra là `5348d84`. Task B xử lý tên, câu lệnh và gợi ý. Task A đã chuyển Studio sang functional core tại `dbb6551`.

Các mục 19–21 và 27 đã tích hợp với API chung. Bộ test gồm 283 trường hợp cho engine và pipeline, tính cả test thiếu parser chạy riêng, cùng 17 test Studio. Xem [bảng đối chiếu](task-c-status.md) và [cách chạy test](../PROJECT_SPEC.md#7-test-inventory). Mục 29 còn phần diễn tập có bấm giờ. Việc nhập cấu hình vào Home Assistant thật vẫn chưa được kiểm chứng.

## Kế hoạch ban đầu

Các buổi và câu hỏi bên dưới ghi lại kế hoạch trước khi tích hợp. Dùng phần tiến độ ở trên để xác định trạng thái hiện tại.

### Môi trường chạy

Làm theo [hướng dẫn cài đặt](../README.md#run-locally) và [chạy hai bộ test](../README.md#test) từ thư mục gốc. Dùng một bản clone riêng cho buổi demo để có thể reset dữ liệu mẫu.

### Câu hỏi ban đầu trước khi tích hợp

| Phối hợp | Điều cần thống nhất | Cách tiếp tục khi chưa có API |
|---|---|---|
| Task A · trạng thái | Nơi lấy history ban đầu, cấu trúc rooms/rules, cách lưu sau `run_command(history, raw_text)`, undo và reset. Trạng thái chung hay theo phiên? | Dùng `env.snapshot()` và `get_response_for_user(text, env)` qua một hàm UI chung. Không đọc hoặc ghi JSON trực tiếp. |
| Task A · mô phỏng | Đơn vị đầu vào, lỗi và định dạng sự kiện của `preview_what_if(state, room, sensor, value)`. | Dùng dữ liệu mẫu trong test. Không gọi `simulate` khi kéo slider vì lệnh này đổi dữ liệu thật. |
| Task A · xuất file | Đã có thiết kế `export_home_assistant_yaml(state)`. Cần chốt API JSON, nội dung và lỗi khi chưa có rule. | Chưa bật tải định dạng chưa được hỗ trợ. Không dùng file lưu nội bộ thay cho cấu hình xuất. |
| Task B · ngôn ngữ | Khi nào hỗ trợ casual English, tên nhiều từ, gợi ý lỗi? Thống nhất ví dụ test. | Dùng DSL hiện có với tên đơn như `kitchen`. |
| Task A + B · Inspector | Chốt các trường thực có trong `reply["debug"]` cho DSL, AST, scope, state diff và lỗi từng bước. | Kiểm thử giao diện bằng fixture. Chỉ trình bày dữ liệu thật khi demo. |

Đề xuất giữ Streamlit và `main.py` làm điểm vào. Tách dần các hàm render vào `ui/` nếu cần. Mọi form và chat đi qua cùng controller. UI chỉ kiểm tra dữ liệu nhập và hiển thị kết quả. Backend quyết định tính hợp lệ, kích hoạt luật và lưu trạng thái.

## 10 buổi thực hiện · 30 mục tiêu

### Buổi 1 · Giữ nguyên hành vi cũ

- [x] **01** `test: capture current chat and sidebar behavior` — Tạo Streamlit AppTest với dữ liệu tạm. Gửi lệnh tạo sensor, kiểm tra sidebar và câu trả lời, thử một câu sai. Không chạm vào nhà đang dùng.
- [x] **02** `refactor: share command submission across studio views` — Tách xử lý gửi lệnh, render phản hồi và trạng thái. Mỗi lần nhấn chỉ chạy đúng một lệnh, kể cả sau rerun.
- [x] **03** `feat: confirm home reset before clearing data` — Có xác nhận và hủy. Hủy giữ nguyên dữ liệu, xác nhận xóa nhà và chat trong môi trường test.

### Buổi 2 · Dashboard

- [x] **04** `feat: organize dashboard chat and automation views` — Điều hướng trên layout wide sẵn có. Chuyển màn hình giữ lịch sử chat và không phát lại lệnh.
- [x] **05** `feat: show home metrics and first device guidance` — Đếm phòng, sensor, actuator và rule từ snapshot. Nhà trống có nút tạo thiết bị đầu tiên.
- [x] **06** `feat: group device cards by room` — Hiển thị tên, loại, đơn vị, trạng thái bằng chữ. Hai phòng có thiết bị cùng tên vẫn hiển thị đúng.

### Buổi 3 · Tạo phòng và thiết bị

- [x] **07** `feat: create a room with its first sensor` — Chọn phòng cũ hoặc nhập phòng mới và khai báo sensor đầu tiên. Grammar hiện tại chưa có lệnh tạo phòng rỗng. Hủy form không tạo dữ liệu.
- [x] **08** `feat: add actuator templates and initial values` — Thêm quạt, đèn hoặc tên tùy chọn, chọn On/Off. Xác nhận đúng phòng và giá trị ban đầu.
- [x] **09** `feat: validate device forms and explain rejected inputs` — Kiểm tra tên trống, đơn vị và trường thiếu. Hiển thị lỗi trùng tên từ backend, giữ nội dung để sửa.

### Buổi 4 · Điều khiển và chat

- [x] **10** `feat: control actuators from device cards` — Chỉ actuator kiểu Bool có nút bật tắt. Khóa widget gồm cả phòng và thiết bị. Thử hai quạt cùng tên ở hai phòng.
- [x] **11** `feat: add clickable chat prompts` — Bắt đầu với `show devices`, `show rules` và câu hỏi theo phòng hiện có. Mỗi lần bấm có đúng một cặp hỏi đáp.
- [x] **12** `feat: show activity and actionable feedback` — Hiển thị thao tác thành công, sự kiện rule và gợi ý sửa lỗi. Không hiện traceback hoặc chi tiết compiler ở chế độ thường.

### Buổi 5 · Guided Rule Builder

- [x] **13** `feat: build typed automation conditions` — Chọn phòng, sensor, toán tử, ngưỡng và đơn vị tương thích. Đổi phòng làm mới danh sách sensor.
- [x] **14** `feat: select automation targets and preview actions` — Chọn actuator và giá trị phù hợp. Xem trước câu dễ hiểu. Thiếu thiết bị thì chỉ cách tạo và khóa lưu.
- [x] **15** `feat: submit automation rules through the controller` — Sinh DSL và gửi một lần. Thử điều kiện nhiệt độ trên 80F bật quạt. Nếu lỗi, số rule không tăng.

### Buổi 6 · Quản lý luật và kiểm thử bản cơ bản

- [x] **16** `feat: list and delete automations with confirmation` — Dùng số thứ tự mới nhất từ danh sách rule. Thử tạo hai rule, hủy xóa, xóa rule đầu và kiểm tra đánh số lại.
- [x] **17** `test: cover the complete visual automation flow` — AppTest tạo sensor, tạo fan, lưu rule qua UI, dùng chat giả lập 30C và xác nhận fan bật. Kiểm tra trường hợp dưới ngưỡng từ trạng thái ban đầu riêng.
- [x] **18** `fix: improve studio layout and keyboard navigation` — Kiểm tra cửa sổ hẹp và rộng, nhãn form, thứ tự Tab, thông báo lỗi và tên dài. Chỉ commit thay đổi thực tế.

**Mốc demo độc lập:** Người dùng tạo được nhà và luật bằng form, kích hoạt luật qua chat và quan sát dashboard. Giữ bản này chạy được trong lúc chờ API mới.

### Buổi 7 · Tích hợp Task A và B

- [x] **19** `refactor: connect studio actions to the history API` — Dùng `run_command` cho Chat và các lệnh do form tạo. Chạy lại các test cũ. Rerun không thêm history, lệnh lỗi không làm mất trạng thái.
- [x] **20** `feat: support casual prompts and multi-word room names` — Dùng dữ liệu tên từ backend, tích hợp normalizer của B. Kiểm tra cùng một thao tác qua form, DSL và casual chat cho kết quả giống nhau từ cùng trạng thái đầu.
- [x] **21** `feat: restore the previous home state with undo` — Khóa Undo khi history rỗng. Sau một lệnh kích hoạt rule, Undo khôi phục cả sensor và actuator theo hợp đồng của A.

### Buổi 8 · What-If và Export

- [x] **22** `feat: preview sensor changes without saving` — Slider hiển thị giá trị hiện tại và dự kiến, các rule sẽ chạy. Đóng preview hoặc tải lại không đổi dữ liệu và history.
- [x] **23** `feat: export Home Assistant YAML from the studio` — Xem trước và tải YAML. Kiểm tra entity, ngưỡng và hành động trùng với rule đã lưu.
- [x] **24** `feat: add JSON downloads and export feedback` — Tải JSON theo schema nhóm thống nhất, kiểm tra đọc lại được. Xử lý nhà trống và lỗi export mà không làm mất dữ liệu.

### Buổi 9 · Inspector và kiểm thử tích hợp

- [x] **25** `feat: inspect canonical commands and AST` — Toggle sidebar mặc định tắt. Khi bật, hiển thị DSL và AST thực của lệnh đã chọn. Nếu parse lỗi, không hiện AST của lệnh trước.
- [x] **26** `feat: inspect scope bindings and state changes` — Hiển thị đúng phòng, thiết bị, giá trị trước và sau. Dùng hai phòng cùng tên quạt để giải thích scope.
- [x] **27** `test: verify preview undo exports and inspector behavior` — Chạy với API thật. Kiểm tra preview không lưu, Undo khôi phục, file xuất đúng, Inspector không thay đổi trạng thái. Ghi rõ phần bị chặn nếu API còn thiếu.

### Buổi 10 · Bàn giao và bảo vệ

- [x] **28** `docs: update studio setup and feature status` — Cập nhật README, đối chiếu PROJECT_SPEC với nhóm, thêm ảnh thật và lệnh đã thử. Phân biệt phần đã chạy và phần còn dự kiến.
- [ ] **29** `docs: write the five-minute studio demo` — Viết `docs/demo-script.md`, chuẩn bị dữ liệu riêng, kết quả mong đợi và ảnh dự phòng. Chạy thử hai lần có bấm giờ.
- [x] **30** `docs: prepare presentation slides and defense notes` — Slide về vấn đề, kiến trúc, thao tác UI, pipeline PPL, kiểm thử, giới hạn và phân công. Chuẩn bị trả lời vì sao UI vẫn qua ANTLR, preview khác simulate thế nào và scope giải quyết trùng tên ra sao.

Nếu API trễ, làm trước bố cục Inspector bằng fixture trong test, viết demo cơ bản, kiểm tra giao diện và chuẩn bị slides. Để mở các mục tích hợp cho đến khi thử với backend thật.

## Kịch bản nghiệm thu và demo 5 phút

Dùng nhà trống trong môi trường demo riêng. Không reset dữ liệu cá nhân. Các câu DSL bên dưới là mốc đối chiếu cho thao tác UI.

| Thời gian | Thao tác | Kết quả phải quan sát được |
|---|---|---|
| 0:00–0:30 | Giới thiệu bài toán và Dashboard | Người dùng thấy nơi bắt đầu mà không cần biết DSL |
| 0:30–1:20 | Tạo `define sensor temp in kitchen as 20C` và `define actuator fan in kitchen as off` qua form | Một phòng, hai thiết bị, quạt tắt |
| 1:20–2:05 | Tạo `when kitchen temp > 80F then set kitchen fan to on` bằng dropdown | Một rule, quạt vẫn tắt |
| 2:05–2:50 | Preview 30 °C rồi chọn **Apply reading** | Preview dự báo quạt bật nhưng nhà vẫn 20C. Lệnh thật đổi thành 30C và bật quạt |
| 2:50–3:45 | Mở Inspector tại lệnh vừa gửi | Giải thích DSL, AST, scope và thay đổi của hai thiết bị |
| 3:45–4:25 | Undo, sau đó hỏi trạng thái bằng chat | Nhiệt độ về 20C, quạt tắt, rule vẫn còn |
| 4:25–5:00 | Tải cấu hình và tổng kết | Chỉ ra ngưỡng và hành động trong cấu hình đã xuất |

Nếu chưa tích hợp đủ, demo mốc buổi 6, dùng `what is kitchen fan?` và `show rules` để kiểm chứng. Ghi rõ các tính năng chưa sẵn sàng.

## Quy trình kiểm tra và Git

Sau từng thay đổi, chạy test liên quan. Trước mỗi PR chạy toàn bộ lệnh dưới đây. Chạy bằng Python trong môi trường ảo của dự án.

```powershell
.\.venv\Scripts\python.exe parserAnalyzer/run.py test
.\.venv\Scripts\python.exe -m unittest discover -s tests/ui -p "test_*.py" -v
git status --short
git diff --check
git diff
```

Stage đúng file của mục vừa làm, xem `git diff --cached` trước khi commit. Không đưa dữ liệu nhà, môi trường Python hay file runtime ngoài phạm vi vào commit. Đề xuất chia PR theo ba mốc: Dashboard và thiết bị (01–12), Automation (13–18), tích hợp và bàn giao (19–30). Nếu nhóm dùng squash merge, số commit trên nhánh chính có thể khác số commit bạn tạo.

Mỗi PR ghi mục tiêu, cách thử, kết quả test, ảnh trước/sau nếu đổi UI và API còn thiếu. Chỉ đánh dấu xong khi đã thử cả trường hợp thành công lẫn thao tác lỗi hoặc hủy có liên quan. Trước bàn giao, chạy lại từ clone sạch và kiểm tra demo không phụ thuộc dữ liệu cá nhân.
