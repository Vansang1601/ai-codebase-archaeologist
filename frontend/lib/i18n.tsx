"use client";

import React, { createContext, useContext, useEffect, useState } from "react";

export type Locale = "en" | "vi";

const translations = {
  en: {
    brand: "Archaeologist",
    navHome: "Home",
    navLibrary: "Library",
    navGuide: "Guide",
    guideTitle: "User guide",
    themeToggle: "Toggle theme",
    introHeading: "About Archaeologist",
    aboutPurpose: "Archaeologist helps developers find their way around an unfamiliar GitHub repository, whether they’re joining a team or picking up an open-source project.",
    navSignIn: "Sign In",
    navSignOut: "Sign Out",
    connecting: "Connecting…",
    inputLabel: "Public or authorized GitHub repository URL",
    btnAnalyze: "Analyze",
    btnAnalyzing: "Analyzing…",
    libraryTitle: "Repository library",
    btnRefresh: "Refresh",
    emptyLibraryTitle: "Add your first repository",
    emptyLibraryDesc: "Your snapshots will appear here once you add a GitHub repository.",
    filesUnit: "files",
    noSnapshot: "No completed snapshot",
    openToRetry: "Open repository to retry",
    btnResync: "Re-analyze",
    btnResyncing: "Analyzing…",
    noSnapshotTitle: "No completed snapshot available",
    noSnapshotDesc: "Click Re-analyze to trigger ingestion and analysis for this repository.",
    tabTimeline: "Timeline",
    tabFindings: "Technical Debt",
    statFiles: "Files Read",
    statSymbols: "Symbols",
    statDeps: "Dependencies",
    statChunks: "Indexed Chunks",
    factSha: "Commit SHA",
    factBranch: "Branch",
    factBranchUnknown: "Not specified",
    filesHeading: "Source Code Explorer",
    filesCountText: "Search among",
    filesCountTotal: "total files",
    filesFilterLabel: "Filter file path",
    filesFilterPlaceholder: "src/app.py or main.py",
    filesEmpty: "No matching files found in this snapshot.",
    filesPrompt: "Select a file to inspect its snapshot source code.",
    linesUnit: "lines",
    askPromptLabel: "Ask a question about this snapshot",
    scoreLabel: "Score",
    timelineHeading: "Commit History",
    timelineSubhead: "Up to 100 recent collected commits for this repository.",
    timelineEmpty: "No commit history found in this repository.",
    graphHeading: "Dependencies & Impact Analysis",
    graphSubhead: "Follow reverse dependencies up to two steps from a source file.",
    impactAffectedHeading: "affected files",
    graphEdgesHeading: "Resolved Internal Dependencies",
    graphEdgesEmpty: "No resolved internal dependencies found in this snapshot.",
    findingsHeading: "Technical Debt Findings",
    findingsSubhead: "Static rule violations for code size, coupling, and circular dependencies.",
    findingsEmpty: "No technical debt detected for current rules.",
    loginTitle: "Sign in to your workspace",
    loginSubtitle: "Choose how you want to sign in to Archaeologist.",
    continueGitHub: "Continue with GitHub",
    continueGoogle: "Continue with Google",
    devLoginTitle: "Local development",
    devLoginDesc: "Use an existing local account or create a workspace for testing.",
    emailLabel: "Email address",
    nameLabel: "Developer Name (optional)",
    btnSignIn: "Sign in",
    btnCreateWorkspace: "Create workspace",
    btnBackHome: "← Back to Home",
    navProfile: "Profile",
    profileSectionPersonal: "Personal Information",
    profileSectionWorkspace: "Workspace & Organization",
    profileSectionAccounts: "Connected Accounts",
    profileSectionSecurity: "Session & Security",
    profileNameLabel: "Full Name",
    profileEmailLabel: "Email Address",
    profileLocaleLabel: "Preferred Interface Language",
    profileJoinedLabel: "Member Since",
    profileWorkspaceNameLabel: "Workspace Name",
    profileTenantIdLabel: "Workspace ID",
    profileRoleLabel: "Assigned Role",
    profileSaveBtn: "Save Profile",
    profileSavingBtn: "Saving…",
    profileSavedNotice: "Profile updated successfully.",
    profileCopyId: "Copy ID",
    profileCopiedNotice: "Copied!",
    profileConnected: "Connected",
    profileActiveSession: "Active session via secure HTTP cookie",
    profileSignOutDesc: "Sign out of your active session on this device.",
    profileGitHubAppCount: "GitHub App Installations",
    phases: {
      queued: "Queued for worker",
      claimed: "Task claimed",
      cloning: "Cloning repository",
      scanning: "Scanning files",
      parsing: "Parsing AST symbols",
      indexing: "Indexing vectors",
      history_mapping: "Mapping Git history",
      findings: "Analyzing technical debt",
      completed: "Analysis completed",
      failed: "Analysis failed",
    },
    status: {
      registered: "Registered",
      open: "Open", closed: "Closed", merged: "Merged",
      queued: "Queued",
      running: "Analyzing",
      ready: "Ready",
      completed: "Completed",
      failed: "Failed",
      high: "High",
      medium: "Medium",
      info: "Info",
    },
  },
  vi: {
    brand: "Archaeologist",
    navHome: "Trang chủ",
    navLibrary: "Thư viện",
    navGuide: "Hướng dẫn",
    guideTitle: "Hướng dẫn sử dụng",
    themeToggle: "Đổi giao diện sáng/tối",
    introHeading: "Về Archaeologist",
    aboutPurpose: "Archaeologist giúp lập trình viên làm quen với một kho mã trên GitHub, từ lúc mới tham gia nhóm đến khi tiếp quản một dự án mã nguồn mở.",
    navSignIn: "Đăng nhập",
    navSignOut: "Đăng xuất",
    connecting: "Đang kết nối…",
    inputLabel: "Liên kết kho GitHub công khai hoặc được cấp quyền",
    btnAnalyze: "Phân tích",
    btnAnalyzing: "Đang mở…",
    libraryTitle: "Thư viện kho mã",
    btnRefresh: "Làm mới",
    emptyLibraryTitle: "Thêm kho mã đầu tiên",
    emptyLibraryDesc: "Các bản phân tích sẽ xuất hiện tại đây khi bạn thêm kho GitHub.",
    filesUnit: "tệp",
    noSnapshot: "Chưa có snapshot hoàn tất",
    openToRetry: "Mở kho để thử lại",
    btnResync: "Phân tích lại",
    btnResyncing: "Đang phân tích…",
    noSnapshotTitle: "Chưa có snapshot hoàn tất",
    noSnapshotDesc: "Chọn Phân tích lại để tạo snapshot cho kho mã này.",
    tabTimeline: "Lịch sử",
    tabFindings: "Nợ kỹ thuật",
    statFiles: "Tệp đã đọc",
    statSymbols: "Ký hiệu mã",
    statDeps: "Phụ thuộc",
    statChunks: "Đoạn đã lập chỉ mục",
    factSha: "Commit SHA",
    factBranch: "Nhánh",
    factBranchUnknown: "Không có thông tin",
    filesHeading: "Trình duyệt mã nguồn",
    filesCountText: "Tìm trong",
    filesCountTotal: "tổng số tệp",
    filesFilterLabel: "Lọc đường dẫn tệp",
    filesFilterPlaceholder: "app/main.py hoặc src/index.ts",
    filesEmpty: "Không tìm thấy tệp phù hợp trong snapshot này.",
    filesPrompt: "Chọn một tệp để đọc mã nguồn theo snapshot.",
    linesUnit: "dòng",
    askPromptLabel: "Câu hỏi về snapshot này",
    scoreLabel: "Điểm truy xuất",
    timelineHeading: "Lịch sử commit",
    timelineSubhead: "Tối đa 100 commit gần nhất đã thu thập của kho.",
    timelineEmpty: "Kho này chưa có commit nào trong lịch sử đã thu thập.",
    graphHeading: "Phụ thuộc và ảnh hưởng",
    graphSubhead: "Tìm các tệp phụ thuộc ngược trong phạm vi hai bước kể từ tệp nguồn.",
    impactAffectedHeading: "tệp chịu ảnh hưởng",
    graphEdgesHeading: "Liên kết nội bộ đã tải",
    graphEdgesEmpty: "Chưa tìm thấy liên kết nội bộ trong snapshot này.",
    findingsHeading: "Nợ kỹ thuật",
    findingsSubhead: "Các dấu hiệu về kích thước mã, số phụ thuộc và chu trình mã.",
    findingsEmpty: "Bộ quy tắc hiện tại chưa ghi nhận dấu hiệu nợ kỹ thuật trong snapshot này.",
    loginTitle: "Đăng nhập không gian làm việc",
    loginSubtitle: "Chọn cách bạn muốn đăng nhập vào Archaeologist.",
    continueGitHub: "Tiếp tục với GitHub",
    continueGoogle: "Tiếp tục với Google",
    devLoginTitle: "Tài khoản phát triển",
    devLoginDesc: "Đăng nhập bằng tài khoản cục bộ hoặc tạo không gian làm việc để kiểm thử.",
    emailLabel: "Địa chỉ email",
    nameLabel: "Họ tên lập trình viên (tùy chọn)",
    btnSignIn: "Đăng nhập",
    btnCreateWorkspace: "Tạo không gian làm việc",
    btnBackHome: "← Quay về trang chủ",
    navProfile: "Hồ sơ",
    profileSectionPersonal: "Thông tin cá nhân",
    profileSectionWorkspace: "Không gian làm việc & Tổ chức",
    profileSectionAccounts: "Tài khoản liên kết",
    profileSectionSecurity: "Phiên đăng nhập & Bảo mật",
    profileNameLabel: "Họ và tên",
    profileEmailLabel: "Địa chỉ email",
    profileLocaleLabel: "Ngôn ngữ giao diện",
    profileJoinedLabel: "Ngày tham gia",
    profileWorkspaceNameLabel: "Tên không gian làm việc",
    profileTenantIdLabel: "Mã không gian làm việc (Tenant ID)",
    profileRoleLabel: "Vai trò trong hệ thống",
    profileSaveBtn: "Lưu thay đổi",
    profileSavingBtn: "Đang lưu…",
    profileSavedNotice: "Cập nhật thông tin thành công.",
    profileCopyId: "Sao chép mã",
    profileCopiedNotice: "Đã chép!",
    profileConnected: "Đã kết nối",
    profileActiveSession: "Phiên làm việc bảo mật qua HTTP cookie",
    profileSignOutDesc: "Đăng xuất khỏi phiên làm việc hiện tại trên thiết bị này.",
    profileGitHubAppCount: "Ứng dụng GitHub đã cài đặt",
    phases: {
      queued: "Đang chờ worker",
      claimed: "Đã nhận tác vụ",
      cloning: "Đang tải kho",
      scanning: "Đang đọc tệp",
      parsing: "Đang phân tích mã",
      indexing: "Đang lập chỉ mục",
      history_mapping: "Đang đọc lịch sử",
      findings: "Đang kiểm tra nợ kỹ thuật",
      completed: "Phân tích hoàn tất",
      failed: "Phân tích thất bại",
    },
    status: {
      registered: "Đã thêm",
      open: "Đang mở", closed: "Đã đóng", merged: "Đã gộp",
      queued: "Đang chờ",
      running: "Đang phân tích",
      ready: "Sẵn sàng",
      completed: "Hoàn tất",
      failed: "Thất bại",
      high: "Mức cao",
      medium: "Mức vừa",
      info: "Thông tin",
    },
  },
};

export type Translations = typeof translations.en;

interface I18nContextType {
  locale: Locale;
  setLocale: (loc: Locale) => void;
  t: Translations;
}

const I18nContext = createContext<I18nContextType>({
  locale: "en",
  setLocale: () => {},
  t: translations.en,
});

export function I18nProvider({ children }: { children: React.ReactNode }) {
  const [locale, setLocaleState] = useState<Locale>("en");

  useEffect(() => {
    // Check cookie or localStorage for preferred locale; default is en
    const match = document.cookie.match(/(^| )NEXT_LOCALE=([^;]+)/);
    const cookieLoc = match ? match[2] : null;
    const stored = (cookieLoc || localStorage.getItem("preferred_locale")) as Locale | null;
    if (stored === "vi" || stored === "en") {
      setLocaleState(stored);
    }
  }, []);

  useEffect(() => { document.documentElement.lang = locale; }, [locale]);

  function setLocale(loc: Locale) {
    setLocaleState(loc);
    try {
      localStorage.setItem("preferred_locale", loc);
      document.cookie = `NEXT_LOCALE=${loc}; path=/; max-age=31536000; SameSite=Lax`;
    } catch {}
  }

  const t = translations[locale] || translations.en;

  return (
    <I18nContext.Provider value={{ locale, setLocale, t }}>
      {children}
    </I18nContext.Provider>
  );
}

export function useI18n() {
  return useContext(I18nContext);
}
