"use client";

import { useI18n } from "../../lib/i18n";
import Icon, { type IconName } from "../components/Icon";

type Feature = [IconName, string, string];

const features: Record<"vi" | "en", Feature[]> = {
  vi: [
    ["folder", "Tổng quan dự án", "Xem mục đích, công nghệ và những tệp nên đọc trước."],
    ["graph", "Luồng xử lý", "Lần từ màn hình đến hàm xử lý và dữ liệu liên quan."],
    ["quote", "Giải thích đoạn mã", "Bôi đen vài dòng để hỏi Archie ngay trong trình xem mã."],
    ["clock", "Lịch sử thay đổi", "Đọc commit và pull request khi dự án có dữ liệu GitHub."],
    ["audit", "Rà soát mã", "Tìm hàm quá dài, phụ thuộc vòng và tệp có thể bị ảnh hưởng khi sửa."],
    ["file", "Xuất báo cáo", "Chọn nội dung cần chia sẻ và tải báo cáo theo định dạng bạn muốn."],
  ],
  en: [
    ["folder", "Project overview", "Find the purpose, technology stack and files to read first."],
    ["graph", "Feature flow", "Trace a screen to the functions and data behind it."],
    ["quote", "Code explanations", "Select a few lines and ask Archie in the code viewer."],
    ["clock", "Change history", "Read commits and pull requests when GitHub history is available."],
    ["audit", "Code review", "Spot long functions, circular imports and files a change could affect."],
    ["file", "Report export", "Choose the sections to share and download your preferred format."],
  ],
};

export default function AboutOverview() {
  const { locale } = useI18n();
  return (
    <section id="about" className="studio-index home-analysis-overview" aria-labelledby="about-heading">
      <h2 id="about-heading">{locale === "vi" ? "Kết quả phân tích gồm những gì?" : "What’s in the analysis?"}</h2>
      <div id="about-features">
        {features[locale].map(([icon, title, body]) => (
          <article key={title}>
            <Icon name={icon} size={21}/>
            <h3>{title}</h3>
            <p>{body}</p>
          </article>
        ))}
      </div>
    </section>
  );
}
