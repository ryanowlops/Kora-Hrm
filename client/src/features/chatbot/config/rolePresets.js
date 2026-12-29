import {
  AlertTriangle,
  Award,
  BarChart3,
  BookOpen,
  Calendar,
  Clock,
  FileText,
  GraduationCap,
  Laptop,
  Users,
  Wand2,
} from 'lucide-react';

export const ROLE_STARTERS = {
  employee: [
    {
      tag: 'Thao tác · 2 bước',
      title: 'Chấm công vào ngay',
      prompt: 'Chấm công vào giúp tôi',
      icon: Clock,
    },
    {
      tag: 'Cá nhân · DB',
      title: 'Số phép & phiếu lương',
      prompt: 'Tôi còn bao nhiêu ngày phép?',
      icon: Calendar,
    },
    {
      tag: 'Văn hóa · DB',
      title: 'Điểm thưởng & BXH',
      prompt: 'Điểm thưởng và bảng xếp hạng của tôi',
      icon: Award,
    },
    {
      tag: 'Học tập · DB',
      title: 'Khóa học & OKR của tôi',
      prompt: 'Tiến độ khóa học đào tạo của tôi',
      icon: GraduationCap,
    },
    {
      tag: 'Thao tác · 2 bước',
      title: 'Xin giấy xác nhận HR',
      prompt: 'Xin giấy xác nhận công tác để làm hồ sơ ngân hàng',
      icon: FileText,
    },
    {
      tag: 'Quy chế · RAG',
      title: 'Tra cứu phúc lợi & phụ cấp',
      prompt: 'Phụ cấp ăn trưa và phúc lợi của công ty gồm những gì?',
      icon: BookOpen,
    },
  ],
  manager: [
    {
      tag: 'Báo cáo · DB',
      title: 'Thống kê nhân sự phòng',
      prompt: 'Thống kê cho tôi tất cả nhân viên',
      icon: Users,
    },
    {
      tag: 'Cảnh báo · AI',
      title: 'Rủi ro nghỉ việc team',
      prompt: 'Phân tích rủi ro nghỉ việc của team',
      icon: AlertTriangle,
    },
    {
      tag: 'Hợp đồng · DB',
      title: 'Hợp đồng sắp hết hạn',
      prompt: 'Danh sách hợp đồng sắp hết hạn',
      icon: FileText,
    },
    {
      tag: 'Chuyên cần · DB',
      title: 'Báo cáo chấm công hôm nay',
      prompt: 'Báo cáo chấm công hôm nay',
      icon: BarChart3,
    },
    {
      tag: 'Thao tác · 2 bước',
      title: 'Duyệt đơn nghỉ của team',
      prompt: 'Duyệt đơn đang chờ của team tôi',
      icon: Wand2,
    },
    {
      tag: 'Quy chế · RAG',
      title: 'Quy định phép & nghỉ ốm',
      prompt: 'Quy định về số ngày phép năm và chế độ nghỉ ốm như thế nào?',
      icon: BookOpen,
    },
  ],
  hr: [
    {
      tag: 'Báo cáo · DB',
      title: 'Thống kê toàn bộ nhân sự',
      prompt: 'Thống kê cho tôi tất cả nhân viên',
      icon: Users,
    },
    {
      tag: 'Cảnh báo · AI',
      title: 'Rủi ro nghỉ việc công ty',
      prompt: 'Phân tích rủi ro nghỉ việc toàn công ty',
      icon: AlertTriangle,
    },
    {
      tag: 'Tuyển dụng · DB',
      title: 'Phễu ứng viên & vị trí mở',
      prompt: 'Thống kê tuyển dụng',
      icon: BarChart3,
    },
    {
      tag: 'Hợp đồng · DB',
      title: 'Hợp đồng sắp hết hạn',
      prompt: 'Danh sách hợp đồng sắp hết hạn',
      icon: FileText,
    },
    {
      tag: 'Điều hành · 2 bước',
      title: 'Tạo báo cáo điều hành',
      prompt: 'Tạo báo cáo điều hành tháng này',
      icon: Wand2,
    },
    {
      tag: 'Tài sản · DB',
      title: 'Tài sản & đào tạo',
      prompt: 'Thống kê tài sản và thiết bị công ty',
      icon: Laptop,
    },
  ],
  admin: [
    {
      tag: 'Điều hành · DB',
      title: 'Thống kê toàn bộ nhân sự',
      prompt: 'Thống kê cho tôi tất cả nhân viên',
      icon: Users,
    },
    {
      tag: 'Cảnh báo · AI',
      title: 'Phân tích rủi ro nghỉ việc',
      prompt: 'Phân tích rủi ro nghỉ việc toàn công ty',
      icon: AlertTriangle,
    },
    {
      tag: 'Hợp đồng · DB',
      title: 'Hợp đồng sắp hết hạn',
      prompt: 'Danh sách hợp đồng sắp hết hạn',
      icon: FileText,
    },
    {
      tag: 'Tuyển dụng · DB',
      title: 'Phễu tuyển dụng trực tiếp',
      prompt: 'Thống kê tuyển dụng',
      icon: BarChart3,
    },
    {
      tag: 'Điều hành · 2 bước',
      title: 'Tạo báo cáo điều hành',
      prompt: 'Tạo báo cáo điều hành tháng này',
      icon: Wand2,
    },
    {
      tag: 'Văn hóa · DB',
      title: 'Điểm thưởng & BXH',
      prompt: 'Điểm thưởng và bảng xếp hạng',
      icon: Award,
    },
  ],
};

export const ROLE_QUICK_CHIPS = {
  employee: [
    'Chấm công vào giúp tôi',
    'Tôi còn bao nhiêu ngày phép?',
    'Điểm thưởng & BXH',
    'Khóa học của tôi',
    'Tài sản tôi đang giữ',
  ],
  manager: [
    'Thống kê cho tôi tất cả nhân viên',
    'Phân tích rủi ro nghỉ việc',
    'Hợp đồng sắp hết hạn',
    'Báo cáo chấm công hôm nay',
    'Duyệt đơn đang chờ của team tôi',
  ],
  hr: [
    'Thống kê cho tôi tất cả nhân viên',
    'Xuất file excel danh sách nhân viên',
    'Phân tích rủi ro nghỉ việc',
    'Hợp đồng sắp hết hạn',
    'Thống kê tuyển dụng',
  ],
  admin: [
    'Thống kê cho tôi tất cả nhân viên',
    'Xuất file excel danh sách nhân viên',
    'Phân tích rủi ro nghỉ việc',
    'Hợp đồng sắp hết hạn',
    'Tạo báo cáo điều hành tháng này',
  ],
};

export function getCapabilitiesForRole(role) {
  const isExec = role === 'admin' || role === 'hr';
  const isMgr = role === 'manager';

  const analytics = [
    ...(isExec || isMgr
      ? [
          { label: 'Thống kê nhân sự tổng hợp', prompt: 'Thống kê cho tôi tất cả nhân viên', instant: true },
          { label: 'Phân tích rủi ro nghỉ việc', prompt: 'Phân tích rủi ro nghỉ việc', instant: true },
          { label: 'Hợp đồng sắp hết hạn (60 ngày)', prompt: 'Danh sách hợp đồng sắp hết hạn', instant: true },
          { label: 'Báo cáo chấm công hôm nay', prompt: 'Báo cáo chấm công hôm nay', instant: true },
          { label: 'Phễu tuyển dụng & ứng viên', prompt: 'Thống kê tuyển dụng', instant: true },
          { label: 'Thống kê bảng lương tháng này', prompt: 'Bảng lương tháng này', instant: true },
          { label: 'Tra cứu hồ sơ nhân viên', prompt: 'Tra cứu nhân viên NV0001', instant: false },
        ]
      : [
          { label: 'Số phép năm còn lại', prompt: 'Tôi còn bao nhiêu ngày phép?', instant: true },
          { label: 'Phiếu lương tháng này', prompt: 'Phiếu lương tháng này của tôi', instant: true },
          { label: 'Chấm công tháng này', prompt: 'Chấm công tháng này của tôi', instant: true },
          { label: 'Hợp đồng hiện tại của tôi', prompt: 'Xem hợp đồng của tôi', instant: true },
        ]),
    { label: 'Tài sản & thiết bị', prompt: isExec || isMgr ? 'Thống kê tài sản công ty' : 'Tài sản tôi đang giữ', instant: true },
    { label: 'Khóa học & đào tạo', prompt: isExec || isMgr ? 'Thống kê đào tạo' : 'Tiến độ khóa học của tôi', instant: true },
    { label: 'Hiệu suất & OKR', prompt: isExec || isMgr ? 'Tổng quan OKR và đánh giá hiệu suất' : 'OKR và điểm đánh giá của tôi', instant: true },
    { label: 'Điểm thưởng & Bảng xếp hạng', prompt: 'Điểm thưởng và bảng xếp hạng', instant: true },
    { label: 'Sinh nhật & nhân sự mới tháng này', prompt: 'Sinh nhật tháng này gồm những ai?', instant: true },
    { label: 'Lịch ca làm việc tuần này', prompt: 'Lịch ca làm việc tuần này của tôi', instant: true },
  ];

  const actions = [
    { label: 'Chấm công vào (Check-in)', prompt: 'Chấm công vào giúp tôi', instant: true },
    { label: 'Chấm công ra (Check-out)', prompt: 'Chấm công ra giúp tôi', instant: true },
    { label: 'Xin nghỉ phép', prompt: 'Xin nghỉ phép ngày mai lý do việc gia đình', instant: false },
    { label: 'Giải trình chấm công', prompt: 'Giải trình chấm công ngày hôm qua vào 08:30 ra 17:30 vì quên chấm công', instant: false },
    { label: 'Xin giấy xác nhận công tác / lương', prompt: 'Xin giấy xác nhận công tác để làm hồ sơ ngân hàng', instant: false },
    { label: 'Đăng ký tăng ca (OT)', prompt: 'Xin tăng ca ngày mai 2 giờ vì hoàn thiện báo cáo', instant: false },
    { label: 'Tặng kudos cho đồng nghiệp', prompt: 'Tặng kudos cho ', instant: false },
    ...(isExec || isMgr
      ? [{ label: 'Duyệt đơn nghỉ phép chờ duyệt', prompt: 'Duyệt đơn đang chờ', instant: true }]
      : []),
    ...(isExec
      ? [
          { label: 'Tạo báo cáo điều hành tháng', prompt: 'Tạo báo cáo điều hành tháng này', instant: true },
          { label: 'Đăng thông báo toàn công ty', prompt: 'Đăng thông báo: ', instant: false },
        ]
      : []),
  ];

  return { analytics, actions };
}

