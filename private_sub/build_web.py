"""Build a versioned Sub-Web overlay from the running, pinned upstream assets."""
import hashlib
from pathlib import Path
import subprocess


def asset(name, expected):
    data = subprocess.check_output(["docker", "exec", "subweb", "cat",
                                    "/usr/share/nginx/html/js/" + name])
    if hashlib.sha256(data).hexdigest() != expected:
        raise RuntimeError(f"Review changed upstream asset: {name}")
    return data.decode()


def replace(js, old, new):
    if js.count(old) != 1:
        raise RuntimeError("Unexpected bundle structure: " + old)
    return js.replace(old, new)


field = """
(0,o._)("div",{class:"col-12"},[
  (0,o._)("label",{class:"form-label",for:"private-key"},"Private 密钥（可选）"),
  (0,o._)("input",{id:"private-key",type:"password",class:"form-control",
    placeholder:"留空使用普通订阅",autocomplete:"off",spellcheck:"false",
    "aria-describedby":"private-hint",
    onInput:e=>{i.privateKey=e.target.value.trim();i.result.subUrl="";i.result.shortUrl=""}}),
  (0,o._)("small",{id:"private-hint",class:"form-text"},
    i.privateKey?"私有转换 · 仅限本站 Clash，默认使用项目规则。请妥善保管链接。":"填写后为 AI 平台加入 MyVPS，密钥仅在本页使用。",1)
]),
"""

guard = """
const key=this.privateKey;
if(key){
  const reject=msg=>{this.$showDialog("warning","私有转换",msg);return false};
  if(!/^[0-9a-f]{64}$/.test(key))return reject("请输入 64 位小写十六进制密钥。");
  if(this.api.replace(/\\/$/,"")!=="https://sub.graywolf.top")
    return reject("请将后端服务切换为本站默认地址。");
  if(this.target!=="clash" || (this.isShowMoreConfig && this.moreConfig.list))
    return reject("请选择 Clash 并关闭纯节点列表。");
}
"""


short_method = r"""
async getShortUrl(){
  if(this.shortBusy||!this.getConverter())return;
  const url=this.result.subUrl;
  if(!/^https:\/\/sub\.graywolf\.top\/(?:private\/[a-f0-9]{64}\/)?sub\?/.test(url)){
    this.$showDialog("warning","本站短链","仅支持本站转换后端。");return;
  }
  this.result.shortUrl="";
  this.shortBusy=true;
  try{
    const key=url.startsWith("https://sub.graywolf.top/sub?")?await new Promise(resolve=>{
      const dialog=document.createElement("dialog");
      dialog.style.cssText="border:0;border-radius:12px;padding:24px;width:min(90vw,400px)";
      dialog.innerHTML='<form method="dialog"><label for="create-key">普通短链 · 输入 Private 密钥授权</label><input class="form-control my-3" type="password" id="create-key" autocomplete="off" required><button class="btn btn-primary" value="ok">创建</button> <button class="btn btn-light" formnovalidate value="cancel">取消</button></form>';
      document.body.append(dialog);
      dialog.onclose=()=>{resolve(dialog.returnValue==="ok"?dialog.querySelector("input").value.trim():"");dialog.remove()};
      dialog.showModal();
    }):null;
    if(key==="")return;
    const res=await fetch("https://s.graywolf.top/api/create",{
      method:"POST",headers:{"Content-Type":"application/json"},
      cache:"no-store",credentials:"omit",redirect:"error",referrerPolicy:"no-referrer",
      body:JSON.stringify({url,key})
    });
    if(!res.ok)throw Error(res.status===403?"密钥无效。":"请使用本站生成的订阅和 HTTP(S) 订阅源。");
    const result=await res.json();
    if(!/^https:\/\/s\.graywolf\.top\/[A-Za-z0-9_-]{22}$/.test(result.url))throw Error("返回格式异常。");
    if(this.result.subUrl!==url)return;
    this.result.shortUrl=result.url;
    this.toCopy(result.url,"自用短链");
  }catch(err){this.$showDialog("warning","短链创建失败",err.message)}
  finally{this.shortBusy=false}
}
"""


def build():
    page = asset("879.47fc0a4e.js", "9ccd206db0743f8e1fefd080702b33f9f6ab8ef8b3ba8863c1906f89a3518167")
    app = asset("app.d1d9196c.js", "25d41861118fde308f9817ccab1880f5ee66d2c2492c0a7157ba2bdb0d2d3df1")
    page = replace(page, "isShowManualApiUrl:!1", 'shortBusy:!1,privateKey:"",isShowManualApiUrl:!1')
    anchor = '(0,o._)("div",U,[D,'
    page = replace(page, anchor, field + anchor)
    page = replace(page, "getConverter(){", "getConverter(){" + guard)
    page = replace(page, "cn(this.urls,this.api,this.target,this.remoteConfig,",
                   'cn(this.urls,key?this.api+"/private/"+key:this.api,this.target,'
                   'this.remoteConfig||(key?"https://raw.githubusercontent.com/VictoriqueDeBlois/'
                   'sub_rule/refs/heads/master/pref_generated.ini":""),')
    page = replace(page, 'placeholder:"点击转换链接"',
                   'type:i.privateKey?"password":"text",autocomplete:"off",placeholder:"点击转换链接"')
    page = replace(page, 'null,512),[[d.nr,i.result.subUrl', 'null,520,["type"]),[[d.nr,i.result.subUrl')
    page = replace(page, 'onClick:t[18]', 'disabled:i.shortBusy,onClick:t[18]')
    page = replace(page, ')},"短链")', ')},"短链",8,["disabled"])')
    start = page.index('getShortUrl(){if(!this.getConverter())')
    end = page.index('}},yl=r(', start)
    page = page[:start] + short_method + page[end:]
    page = replace(page, 'placeholder:"点击获取短链"', 'type:"password",autocomplete:"off",placeholder:"自用短链（自动复制）"')
    page = replace(page, 'shortUrl:window.config.shortUrl', 'shortUrl:"https://s.graywolf.top"')
    page = replace(page, 'this.result.subUrl=cn(', 'this.result.shortUrl="",this.result.subUrl=cn(')
    page = replace(page, 'type:i.privateKey?"password":"text"', 'type:i.privateKey||i.api.includes("/private/")?"password":"text"')
    page = replace(page, 'o&&(document.body.removeChild(r),fl(', 'o&&(fl(')
    page = replace(page, '兼容性")}}else this.$showDialog', '兼容性")}finally{r.remove()}}else this.$showDialog')
    version = hashlib.sha256(page.encode()).hexdigest()[:12]
    app = replace(app, '879:"47fc0a4e"', f'879:"{version}"')
    out = Path(__file__).parent
    (out / f"879.{version}.js").write_text(page, encoding="utf-8")
    (out / f"app.{version}.js").write_text(app, encoding="utf-8")
    print(version)


if __name__ == "__main__":
    build()
