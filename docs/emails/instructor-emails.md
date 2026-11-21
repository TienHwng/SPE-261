Các bạn nhận được email này vì các bạn thuộc nhóm được làm lại BTL. Trong các trường hợp này, các bạn có một số nội dung linh tinh nhưng chưa đến mức nghiêm trọng hủy bỏ BTL nên được làm làm lại bài làm hệ thống bất đồng bộ.

Thông tin đề tài bất đồng bộ làm lại như sau:

"Các nhóm thực hiện đo đạc hệ thống giao tiếp/hoạt động bất đồng bộ asynchronous communication/operation như hệ thống asyncio trong tài liệu mô tả BTL. Các bạn làm đề như mô tả trong tài liệu BTL. về cơ chế bất đồng bộ asyncio.

Thời gian hiện thực sẽ được reset 2 tuần từ ngày tổ chức lại nhóm tức là hôm nay đến hết cuối tuần 28/11/2026.

Về thời gian hạn chế, các bạn là SV năm cuối do vậy không quá đặt nặng về code và các em đang làm LVTN. Do vậy, các em được sử dụng SI agent để hỗ trợ code. Tuy nhiên, các em sử dụng có trách nhiệm kiểm tra và đảm bảo không có rác SI sinh ra. SI thường hay ngụy tạo kết quả, chạy các xử lý sơ sài do vậy các em phải có trách nhiệm kiểm tra và chịu trách nhiệm về nội dung nộp."

Các mục tiêu môn học, 10 steps xác định các yếu tố, thực hiện các đo đạc xử lý số liệu và phân tích đánh giá mới là mục tiêu của môn học chứ không phải code. Do vậy, các em sử dụng SI cố gắng tập trung vào outcome các môn học để phân tích và đánh giá được ưu nhược điểm của hệ thống asyncio.

Trong ví dụ ngữ cảnh network connection, các bạn đã học năm ngoái về network với Eventloop dùng trong javascript hay Python (các bạn có thể chạy với các cấu hình GIL và no GIL) hoặc Java Loom nếu nhóm có điều...

---

Chào các em,

 Căn cứ vào đề nghị của GV Lý thuyết về việc cứu xét các trường hợp xử lý ngừng thực hiện BTL môn học. Mình quyết định triển khai thực hiện GĐ 2 của các nhóm: 

 SPE-CC-003
 SPE-CC-004
 SPE-CC-005
 SPE-CC-009

 Các nhóm có các nội dung kết quả làm GĐ1 (Phase 1) bị xử lý tạm dừng sẽ được tiếp tục thực hiện GĐ2 với các quy định như sau:
 - Điểm GĐ 1 không được chấm, do vậy các em sẽ được 1 điểm trên 3 điểm của GD1. Điều này có nghĩa là các em sẽ được tối đa 8 điểm.
 
Lưu ý: Việc này để đảm bảo tính công bằng với các bạn không có sai sót trong nội dung bài nộp GD1 chỉ làm sai đề sẽ được 2 điểm trên 3 điểm. Các bạn đã được làm lại đề ở lần trước và điểm tối đa của các bạn là 9 điểm. Nhóm các em sẽ bị trừ 2 điểm của GD1

 - Đề tài các em bị hủy do các sai sót nghiêm trọng.
 - Các em tiến hành gdd2 thiết kế hiện thực, đo đạc và thử nghiệm theo mô tả hệ thống đề bài BTL bao gồm:
 + Hệ thống bất đồng bộ sử dụng Eventloop (ví dụ javascript nodejs, python)
 
 Các so sánh đánh giá được thực hiện giữa các cơ chế bất đồng bộ khác nhau, bao gồm:
 -  Cơ chế 1: Single thread với javascript Nodejs hay python
 -  Cơ chế 2: Multiple kernel thread với Bun.js hay python với cơ chế unlock GIL (python 13 trở lên)
 -  Cơ chế 3: Multiple virtual thread với Java Spring Loom (Java sử dụng thread pool có hỗ trợ sẵn multiple kernel thread)

  Các công cụ mô phỏng được sử dụng cần được verify (theo lý thuyết mô phỏng) để đảm bảo việc mô phỏng đúng với hệ thống thực tế trước khi tiến hành các so sánh (validation).

Trân trọng
Phuong-D Nguyen

---

Chào các bạn,

 Do đây là phương án mình xử lý theo đề xuất của giáo viên các bạn. Do thời gian không bao gồm xác định hệ thống (hệ thống mặc định trong mô tả của BTL). Nên mình sẽ tính lại thời gian 2 tuần của GD2 la từ hôm nay đến hết ngày 3/12/2026. 

  Sau đó phương án GD3 examiner vẫn tiến hành trong 1 tuần tiếp theo bình thường.

  Vì các phương án là đề xuất bất thường, nên nếu các bạn có gì chưa rõ, hoặc mình thiếu các mốc thời gian, quy định, các bạn cứ phản hồi với mình.

Trân trọng
Phuong-D Nguyen

---

Câu hỏi:
Nhóm em chào hai thầy, 
Đầu tiên, nhóm SPE-CC-005 xin chân thành cảm ơn thầy Duy vì đã cho tụi em cơ hội tiếp tục thực hiện bài tập lớn lần này. Nhân dịp kỷ niệm Ngày Nhà giáo Việt Nam 20/11, em xin đại diện nhóm chúc hai thầy thật nhiều niềm vui và hạnh phúc! 

Về bài tập lớn, nhóm em có vài câu hỏi như sau: 
1. Thầy yêu cầu “hệ thống mặc định trong mô tả của BTL” 

Nhóm em sẽ dựa vào thiết kế này để hiện thực giai đoạn 2 và đánh giá được thực hiện giữa các cơ chế bất đồng bộ khác nhau, hay cần dựa vào thiết kế này để làm theo yêu cầu đề, thiết kế thêm đủ 6 loại queue?

2. Nhóm em nghĩ là sẽ dùng hệ thống như trên rồi với giai đoạn 2 thì mình sẽ tập trung vào so sánh 3 cơ chế bất đồng bộ, còn hệ thống thì sẽ chỉ dùng loại mặc định trong đề thay vì thiết kế lại 6 loại hàng đợi. 

3. Về cơ chế 3, nhóm em muốn hỏi là sẽ bắt buộc sử dụng Java Spring Loom chứ không được sử dụng công cụ nào khác để hiện thực phải không ạ?

Một lần nữa, nhóm em xin chân thành cảm ơn thầy!

Trân trọng,



Câu trả lời của giảng viên:
Chào em,

Các em cần đọc kỹ lại đề bài. Đề bài yêu cầu về hệ thống với giao tiếp bất đồng bộ (asynchronous comm) hay các hoạt động bất đồng bộ (async operation).

Trong đề đã có sẵn các ví dụ về asyncio, các em cứ chạy các ví dụ đó trước khi hỏi, làm ơn. Yêu cầu này hoàn toàn không liên quan gì đến hàng đợi (queuing), hàng đợi chỉ là công cụ (background) em chưa chạy em đã thấy hàng đợi đâu mà đòi làm, chạy sẽ thấy đừng có bỏ AI rác lấy mấy cái text rồi hỏi. Câu hỏi của em tự nhiên các loại queuing là cho thấy em chưa hề chạy và phân tích kết quả. Chạy đọc cái kết quả sẽ thấy hàng đợi.

Chả liên quan gì 6 loại hàng đợi, các yêu cầu của một hệ thống có asynchronous đã rõ và có cả ví dụ nhiều loại asynchronous trong thư viện asyncio.
Hệ thống trên của em lại là hệ thống tào lao. Bất đồng bộ có nhiều cách làm.
event loop (python asyncio hay javascript)
multi kernel thread (bun hay python with modified sửa GIL từ version 3.13)
multi virtual thread (java spring loom)
Em phân biệt giữa hệ thống (asyncio, javascript, bun hay java spring loom) và các mô phỏng sử dụng công cụ mô phỏng (DES) để mô phỏng lại các hệ thống. Phát biểu của em lẫn lộn giữa hai khái niệm này vậy, Hệ thống thực tế thì có liên quan gì mô phỏng và làm gì được bên trong mô phỏng. Mô phỏng là sử dụng công dụ để mô phỏng lại hệ thống thực.

Trân trọng,
Phuong-D Nguyen
