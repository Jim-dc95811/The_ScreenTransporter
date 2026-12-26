// Diagnostic-only read-only viewer for The Screen Transporter.
// Windows x64, CEF Views (windowed rendering and normal OS audio).
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>
#include "include/cef_app.h"
#include "include/cef_client.h"
#include "include/cef_sandbox_win.h"
#include "include/cef_version.h"
#include "include/cef_permission_handler.h"
#include "include/cef_resource_request_handler.h"
#include "include/views/cef_browser_view.h"
#include "include/views/cef_browser_view_delegate.h"
#include "include/views/cef_label_button.h"
#include "include/views/cef_button_delegate.h"
#include "include/views/cef_textfield.h"
#include "include/views/cef_textfield_delegate.h"
#include "include/views/cef_box_layout.h"
#include "include/views/cef_window.h"
#include "include/views/cef_window_delegate.h"
#include "receiver_address.h"
#include "diagnostic_viewer.h"
#include "include/wrapper/cef_stream_resource_handler.h"
#include <algorithm>
#include <cstdio>
#include <filesystem>
#include <fstream>
#include <memory>
#include <mutex>
#include <utility>

namespace {
enum { JOIN=1, LEAVE=2, FULL=3, EXIT_FULL=4 };
constexpr auto kTitle = "The Screen Transporter - Clock Diagnostic Receiver";
constexpr auto kCsvHeader = "utc_iso,local_elapsed_s,event,segment,eligible,session_index,group_revision,server_time_s,target_s,media_time_s,phase_error_ms,playback_rate,command_integral_local_s,buffer_ahead_s,paused,seeking,ready_state,decoded_frames,dropped_frames,bytes_received,raw_clock_offset_s,applied_clock_offset_s,rtt_ms,clock_sample_accepted,clock_midpoint_local_s,metadata_age_s,group_running,target_limited,visible,seek_commands,rate_changes,clock_sample_server_s,decision";
constexpr size_t kLogCap = 256ull * 1024 * 1024;
bool valid_row(const std::string& row) {
  if(row.size()>2048 || row.size()<40 || std::count(row.begin(),row.end(),',')!=32 ||
     row[0]<'0'||row[0]>'9')return false;
  return std::all_of(row.begin(),row.end(),[](unsigned char ch){
    return (ch>='0'&&ch<='9')||(ch>='A'&&ch<='Z')||(ch>='a'&&ch<='z')||
      ch==','||ch=='.'||ch=='-'||ch==':'||ch=='_'||ch=='+';
  });
}
struct State {
  std::mutex mutex;
  std::string base, test_url;
  bool full=false, test_passed=false, closing=false;
  std::filesystem::path settings;
  std::ofstream log;
  size_t log_bytes=0;
  unsigned log_sequence=0;
  bool log_failed=false;
  bool start_log(){
    log.close();log.clear();log_bytes=0;log_failed=false;
    std::error_code ec;auto dir=std::filesystem::current_path(ec).parent_path().parent_path()/L"logs";
    if(ec)return false;
    std::filesystem::create_directories(dir,ec);if(ec)return false;
    SYSTEMTIME now;GetSystemTime(&now);char name[128];
    std::snprintf(name,sizeof(name),"ClockDiag-%04u%02u%02u-%02u%02u%02uZ-p%lu-%u.csv",
       now.wYear,now.wMonth,now.wDay,now.wHour,now.wMinute,now.wSecond,
       static_cast<unsigned long>(GetCurrentProcessId()),++log_sequence);
    log.open(dir/name,std::ios::binary|std::ios::out|std::ios::trunc);
    if(!log)return false;
    log<<kCsvHeader<<"\n";log.flush();log_bytes=std::char_traits<char>::length(kCsvHeader)+1;
    return !!log;
  }
  void record(const std::string& row){
    if(log_failed||!valid_row(row))return;
    if(!log||log_bytes+row.size()+1>kLogCap){log_failed=true;title("LOGGING STOPPED - disk error or 256 MB limit; disconnect and save CSV");return;}
    log<<row<<"\n";log.flush();log_bytes+=row.size()+1;
    if(!log){log_failed=true;title("LOGGING STOPPED - disk write failed");}
  }
  CefRefPtr<CefWindow> window;
  CefRefPtr<CefPanel> bar;
  CefRefPtr<CefTextfield> address;
  CefRefPtr<CefBrowser> browser;
  CefRefPtr<CefLabelButton> join_button;
  std::string origin() { std::lock_guard<std::mutex> lock(mutex); return base; }
  void origin(std::string s) {std::lock_guard<std::mutex> lock(mutex);base=std::move(s);}
  void title(const std::string& status) {
    if(window) window->SetTitle(std::string(kTitle)+" - "+status);
  }
  void fullscreen(bool value) {
    if(!window||!bar||full==value)return;
    full=value;bar->SetVisible(!value);window->SetFullscreen(value);window->Layout();
  }
  void join() {
    if(!browser||!address||closing)return;
    auto url=receiver::normalize(address->GetText().ToString());
    if(!url){title("Enter a private IPv4 address or the displayed viewer URL");address->RequestFocus();return;}
    if(!origin().empty()){title("Disconnect before starting a new diagnostic log");return;}
    if(!start_log()){title("Cannot create logs folder - extract to a writable folder");return;}
    origin(*url);address->SetText(*url);title("Connecting and logging...");
    if(test_url.empty()&&!settings.empty()){
      std::error_code ec;
      std::filesystem::create_directories(settings.parent_path(),ec);
      if(!ec){std::ofstream out(settings,std::ios::trunc);out<<*url<<"\n";}
    }
    browser->GetMainFrame()->LoadURL(*url);
  }
  void leave() {
    if(!browser||closing)return;
    fullscreen(false);origin("");log.close();title("Disconnected - CSV saved in logs folder");
    browser->GetMainFrame()->LoadURL("about:blank");
    if(address)address->RequestFocus();
  }
};
class Client final : public CefClient,public CefLifeSpanHandler,public CefLoadHandler,
 public CefDisplayHandler,public CefRequestHandler,public CefResourceRequestHandler,
 public CefPermissionHandler,public CefDownloadHandler,public CefContextMenuHandler {
 public:
  explicit Client(std::shared_ptr<State> s):s_(std::move(s)){}
  CefRefPtr<CefLifeSpanHandler> GetLifeSpanHandler() override{return this;}
  CefRefPtr<CefLoadHandler> GetLoadHandler() override{return this;}
  CefRefPtr<CefDisplayHandler> GetDisplayHandler() override{return this;}
  CefRefPtr<CefRequestHandler> GetRequestHandler() override{return this;}
  CefRefPtr<CefPermissionHandler> GetPermissionHandler() override{return this;}
  CefRefPtr<CefDownloadHandler> GetDownloadHandler() override{return this;}
  CefRefPtr<CefContextMenuHandler> GetContextMenuHandler() override{return this;}
  // Preserve the media pipeline; silence output at the CEF host boundary.
  void OnAfterCreated(CefRefPtr<CefBrowser> browser) override{
    s_->browser=browser;browser->GetHost()->SetAudioMuted(true);if(s_->join_button)s_->join_button->SetEnabled(true);
  }
  void OnBeforeClose(CefRefPtr<CefBrowser>) override{s_->closing=true;s_->log.close();s_->browser=nullptr;}
  bool OnBeforePopup(CefRefPtr<CefBrowser>,CefRefPtr<CefFrame>,int,const CefString&,
    const CefString&,CefLifeSpanHandler::WindowOpenDisposition,bool,const CefPopupFeatures&,CefWindowInfo&,
    CefRefPtr<CefClient>&,CefBrowserSettings&,CefRefPtr<CefDictionaryValue>&,bool*) override{return true;}
  bool OnBeforeBrowse(CefRefPtr<CefBrowser>,CefRefPtr<CefFrame> frame,
      CefRefPtr<CefRequest> request,bool,bool) override{
    auto url=request->GetURL().ToString();auto base=s_->origin();
    return !frame->IsMain() || (url!="about:blank" &&
      (base.empty()||(url!=base&&url!=base+"index.html")));
  }
  CefRefPtr<CefResourceRequestHandler> GetResourceRequestHandler(CefRefPtr<CefBrowser>,
      CefRefPtr<CefFrame>,CefRefPtr<CefRequest>,bool,bool,const CefString&,bool&) override{return this;}
  ReturnValue OnBeforeResourceLoad(CefRefPtr<CefBrowser>,CefRefPtr<CefFrame>,
      CefRefPtr<CefRequest> request,CefRefPtr<CefCallback>) override{
    auto url=request->GetURL().ToString();auto method=request->GetMethod().ToString();
    return (url=="about:blank"&&method=="GET") ||
       receiver::read_only_resource(s_->origin(),url,method)?RV_CONTINUE:RV_CANCEL;
  }
  CefRefPtr<CefResourceHandler> GetResourceHandler(CefRefPtr<CefBrowser>,CefRefPtr<CefFrame> frame,
      CefRefPtr<CefRequest> request) override {
    // Only the selected origin's top-level page is replaced; all media and timing GETs go directly to the broadcaster.
    const auto base=s_->origin();const auto url=request->GetURL().ToString();
    if(frame&&frame->IsMain()&&!base.empty()&&request->GetMethod().ToString()=="GET"&&
       (url==base||url==base+"index.html")){
      CefResponse::HeaderMap headers;headers.emplace("Cache-Control","no-store");
      headers.emplace("Content-Security-Policy","default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src 'self' data:; media-src blob:; connect-src 'self'; base-uri 'none'; form-action 'none'");
      auto stream=CefStreamReader::CreateForData(kDiagnosticPage,sizeof(kDiagnosticPage));
      return new CefStreamResourceHandler(200,"OK","text/html",headers,stream);
    }
    return nullptr;
  }
  void OnProtocolExecution(CefRefPtr<CefBrowser>,CefRefPtr<CefFrame>,CefRefPtr<CefRequest>,bool& allow) override{allow=false;}
  bool OnRequestMediaAccessPermission(CefRefPtr<CefBrowser>,CefRefPtr<CefFrame>,
      const CefString&,uint32_t,CefRefPtr<CefMediaAccessCallback> callback) override{
    callback->Cancel();return true;
  }
  bool OnShowPermissionPrompt(CefRefPtr<CefBrowser>,uint64_t,const CefString&,uint32_t,
      CefRefPtr<CefPermissionPromptCallback> callback) override{
    callback->Continue(CEF_PERMISSION_RESULT_DENY);return true;
  }
  bool CanDownload(CefRefPtr<CefBrowser>,const CefString&,const CefString&) override{return false;}
  bool OnBeforeDownload(CefRefPtr<CefBrowser>,CefRefPtr<CefDownloadItem>,const CefString&,
      CefRefPtr<CefBeforeDownloadCallback>) override{return true;}
  void OnBeforeContextMenu(CefRefPtr<CefBrowser>,CefRefPtr<CefFrame>,CefRefPtr<CefContextMenuParams>,
      CefRefPtr<CefMenuModel> model) override{model->Clear();}
  void OnFullscreenModeChange(CefRefPtr<CefBrowser>,bool full) override{s_->fullscreen(full);}
  void OnLoadError(CefRefPtr<CefBrowser>,CefRefPtr<CefFrame> frame,ErrorCode code,
      const CefString&,const CefString& failed) override{
    if(frame->IsMain()&&code!=ERR_ABORTED&&failed.ToString()==s_->origin())
      s_->title("Could not connect - check address and Wi-Fi, then Join");
  }
  void OnLoadEnd(CefRefPtr<CefBrowser>,CefRefPtr<CefFrame> frame,int status) override{
    if(!frame->IsMain())return;
    auto url=frame->GetURL().ToString();
    if(url=="about:blank"){
      if(!s_->test_url.empty()&&s_->origin().empty()&&s_->address){
        s_->address->SetText(s_->test_url);s_->join();return;
      }
      frame->ExecuteJavaScript(R"JS(document.body.style.cssText='margin:0;background:#111b29;color:#e7edf6;display:grid;place-items:center;height:100vh;font:20px system-ui';
      document.body.textContent='Enter the broadcaster address above, then select Join.';)JS",url,0);
      return;
    }
    if(url!=s_->origin())return;
    if(s_->browser)s_->browser->GetHost()->SetAudioMuted(true);
    if(status!=200){s_->title("Could not connect - check address and Wi-Fi, then Join");return;}
    s_->title("Connected - logging CSV");
  }
  bool OnConsoleMessage(CefRefPtr<CefBrowser> browser,cef_log_severity_t,const CefString& message,
      const CefString&,int) override{
    if(s_->origin().empty()||browser->GetMainFrame()->GetURL().ToString()!=s_->origin())return false;
    const auto m=message.ToString();
    if(m.starts_with("ST_DIAG_ROW ")){
      s_->record(m.substr(12));
      if(!s_->test_url.empty()&&m.find(",sample,")!=std::string::npos){
        std::printf("%s\n",m.c_str());std::fflush(stdout);
      }
      return true;
    }
    if(m=="ST_DIAG_READY"){
      if(!s_->test_url.empty()){std::printf("ST_DIAG_READY\n");std::fflush(stdout);}
      return true;
    }
    if(m=="ST_DIAG_PLAYING_MUTED"&&!s_->test_url.empty()&&!s_->test_passed){
      if(!s_->log_failed&&s_->log_bytes>1000){
        std::printf("ST_DIAG_MUTE element=1 host=%d\n",browser->GetHost()->IsAudioMuted());std::fflush(stdout);
        std::printf("ST_DIAG_PLAYING\n");std::fflush(stdout);
        s_->test_passed=true;
        if(s_->window)s_->window->Close();
      }else{
        std::printf("ST_DIAG_PROOF_REJECTED log_failed=%d bytes=%zu muted=%d\n",s_->log_failed,s_->log_bytes,browser->GetHost()->IsAudioMuted());std::fflush(stdout);
      }
      return true;
    }
    if(!s_->test_url.empty()){std::printf("CEF: %s\n",m.c_str());std::fflush(stdout);}
    return false;
  }

 private:
  std::shared_ptr<State> s_;
  IMPLEMENT_REFCOUNTING(Client);
};
class Controls final : public CefButtonDelegate,public CefTextfieldDelegate{
 public:
  explicit Controls(std::shared_ptr<State> s):s_(std::move(s)){}
  void OnButtonPressed(CefRefPtr<CefButton> b) override{
    switch(b->GetID()){case JOIN:s_->join();break;case LEAVE:s_->leave();break;
    case FULL:s_->fullscreen(!s_->full);break;}
  }
  bool OnKeyEvent(CefRefPtr<CefTextfield>,const CefKeyEvent& e) override{
    if(e.type==KEYEVENT_RAWKEYDOWN&&e.windows_key_code==VK_RETURN){s_->join();return true;}return false;
  }
 private:
  std::shared_ptr<State> s_;
  IMPLEMENT_REFCOUNTING(Controls);
};
class ViewDelegate final : public CefBrowserViewDelegate{
 public:
  cef_runtime_style_t GetBrowserRuntimeStyle() override{return CEF_RUNTIME_STYLE_ALLOY;}
 private:
  IMPLEMENT_REFCOUNTING(ViewDelegate);
};
class WindowDelegate final : public CefWindowDelegate{
 public:
  explicit WindowDelegate(std::shared_ptr<State> s):s_(std::move(s)){}
  cef_runtime_style_t GetWindowRuntimeStyle() override{return CEF_RUNTIME_STYLE_ALLOY;}
  CefSize GetPreferredSize(CefRefPtr<CefView>) override{return CefSize(1050,720);}
  CefSize GetMinimumSize(CefRefPtr<CefView>) override{return CefSize(640,400);}
  void OnWindowCreated(CefRefPtr<CefWindow> window) override{
    s_->window=window;
    CefBoxLayoutSettings vertical;vertical.horizontal=false;
    auto layout=window->SetToBoxLayout(vertical);
    s_->bar=CefPanel::CreatePanel(nullptr);
    CefBoxLayoutSettings horizontal;horizontal.horizontal=true;
    horizontal.inside_border_horizontal_spacing=8;horizontal.inside_border_vertical_spacing=6;
    horizontal.between_child_spacing=8;horizontal.minimum_cross_axis_size=36;
    auto row=s_->bar->SetToBoxLayout(horizontal);
    CefRefPtr<Controls> controls=new Controls(s_);
    s_->address=CefTextfield::CreateTextfield(controls);
    s_->address->SetPlaceholderText("Broadcaster address (e.g. 192.168.2.44:8834)");
    if(!s_->settings.empty()){std::ifstream in(s_->settings);std::string saved;
      if(std::getline(in,saved)){auto url=receiver::normalize(saved);if(url)s_->address->SetText(*url);}}
    s_->bar->AddChildView(s_->address);row->SetFlexForView(s_->address,1);
    auto add=[&](const char* label,int id){
      auto b=CefLabelButton::CreateLabelButton(controls,label);b->SetID(id);s_->bar->AddChildView(b);return b;
    };
    s_->join_button=add("Join",JOIN);s_->join_button->SetEnabled(false);
    add("Disconnect",LEAVE);add("Fullscreen",FULL);
    window->AddChildView(s_->bar);
    CefBrowserSettings settings;
    auto view=CefBrowserView::CreateBrowserView(new Client(s_),"about:blank",settings,nullptr,nullptr,new ViewDelegate());
    if(!view){window->Close();return;}
    window->AddChildView(view);layout->SetFlexForView(view,1);
    view->SetPreferAccelerators(true);
    window->SetAccelerator(FULL,VK_F11,false,false,false,true);
    window->SetAccelerator(EXIT_FULL,VK_ESCAPE,false,false,false,true);
    s_->title("Enter the broadcaster address, then Join");
    window->Show();s_->address->RequestFocus();
  }
  bool CanClose(CefRefPtr<CefWindow>) override{
    return !s_->browser||s_->browser->GetHost()->TryCloseBrowser();
  }
  bool OnAccelerator(CefRefPtr<CefWindow>,int id) override{
    if(id==FULL){s_->fullscreen(!s_->full);return true;}
    if(id==EXIT_FULL&&s_->full){s_->fullscreen(false);return true;}return false;
  }
  void OnWindowDestroyed(CefRefPtr<CefWindow>) override{
    s_->window=nullptr;s_->bar=nullptr;s_->address=nullptr;s_->join_button=nullptr;CefQuitMessageLoop();
  }
 private:
  std::shared_ptr<State> s_;
  IMPLEMENT_REFCOUNTING(WindowDelegate);
};
class App final : public CefApp,public CefBrowserProcessHandler {
 public:
  explicit App(std::shared_ptr<State> s):s_(std::move(s)){}
  CefRefPtr<CefBrowserProcessHandler> GetBrowserProcessHandler() override{return this;}
  void OnBeforeCommandLineProcessing(const CefString& process,CefRefPtr<CefCommandLine> cmd) override{
    if(process.empty())cmd->AppendSwitchWithValue("autoplay-policy","no-user-gesture-required");
  }
  void OnContextInitialized() override{CefWindow::CreateTopLevelWindow(new WindowDelegate(s_));}
 private:
  std::shared_ptr<State> s_;
  IMPLEMENT_REFCOUNTING(App);
};
}
CEF_BOOTSTRAP_EXPORT int RunConsoleMain(int argc,char* argv[],void* sandbox_info,cef_version_info_t*){
  CefMainArgs args(GetModuleHandleW(nullptr));
  auto child=CefExecuteProcess(args,nullptr,sandbox_info);if(child>=0)return child;
  if(!sandbox_info){std::fprintf(stderr,"CEF sandbox required.\n");return 2;}
  auto s=std::make_shared<State>();
  if(argc==2){
    std::string v=argv[1];if(!v.starts_with("--self-test="))return 2;
    auto url=receiver::normalize(v.substr(12));
    if(!url||!url->starts_with("http://127.0.0.1:"))return 2;s->test_url=*url;
  }else if(argc!=1)return 2;
  // Only a last address is persisted. Each run gets its own temporary CEF profile.
  wchar_t local[32768];auto n=GetEnvironmentVariableW(L"LOCALAPPDATA",local,32768);
  if(n>0&&n<32768&&s->test_url.empty())s->settings=std::filesystem::path(local)/L"ScreenTransporterClockDiagnostic"/L"last-address.txt";
  std::error_code ec;
  auto tmp=std::filesystem::temp_directory_path(ec);if(ec)return 2;
  auto cache=tmp/(L"screen-transporter-clock-diagnostic-"+std::to_wstring(GetCurrentProcessId())+L"-"+std::to_wstring(GetTickCount64()));
  CefSettings settings;settings.no_sandbox=false;settings.command_line_args_disabled=true;
  CefString(&settings.root_cache_path)=cache.wstring();
  CefRefPtr<App> app=new App(s);
  if(!CefInitialize(args,settings,app,sandbox_info))return 2;
  CefRunMessageLoop();CefShutdown();
  std::filesystem::remove_all(cache,ec);
  return s->test_url.empty()||s->test_passed?0:1;
}
