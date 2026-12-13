import json
import os
from datetime import datetime
import pytz


def modify_api(src_path, dest_path):
    """从 src_api.json 复制 lives、parses、ads 属性到 api.json"""
    try:
        # 读取源文件
        with open(src_path, 'r', encoding='utf-8') as f:
            src_data = json.load(f)
        
        # 如果目标文件不存在，创建空字典
        if not os.path.exists(dest_path):
            dest_data = {}
        else:
            with open(dest_path, 'r', encoding='utf-8') as f:
                dest_data = json.load(f)
        
        # 要替换的属性列表
        attrs_to_replace = ['lives', 'parses', 'ads']
        
        # 复制属性
        for attr in attrs_to_replace:
            if attr in src_data:
                dest_data[attr] = src_data[attr]
        
        # 写入目标文件
        with open(dest_path, 'w', encoding='utf-8') as f:
            json.dump(dest_data, f, indent=4, ensure_ascii=False)
        
        print(f"✅ Successfully updated {dest_path}")
    
    except Exception as e:
        print(f"❌ 修改api.json出错: {str(e)}")
        raise

def replace_dead_source(dest_path):
    """修复失效的采集源：把内置的 csp_AppYQK（一起影视）替换为可用的 CMS 采集接口。
    该接口实测可用（列表/搜索/详情/播放均正常），数据持续更新。
    """
    REPLACE_API = "http://110.42.66.100:12678/api.php/provide/vod/from/kl/"
    try:
        with open(dest_path, 'r', encoding='utf-8') as f:
            data = json.load(f)

        changed = False
        for site in data.get('sites', []):
            if site.get('api') == 'csp_AppYQK':
                site['api'] = REPLACE_API
                site['searchable'] = 1
                site['quickSearch'] = 1
                site['filterable'] = 1
                site.pop('ext', None)
                changed = True
                print(f"✅ 已修复失效源: {site.get('key')} -> {REPLACE_API}")

        if changed:
            with open(dest_path, 'w', encoding='utf-8') as f:
                json.dump(data, f, indent=4, ensure_ascii=False)
    except Exception as e:
        print(f"❌ 修复采集源出错: {str(e)}")
        raise


def apply_custom_spiders(dest_path):
    """把自定义 T3 爬虫源写入 api.json。

    工作流每次会用上游 ZIP 覆盖 api.json，但会在清理时备份并恢复
    ./tvbox/TVBoxOSC/tvbox/py/ 里的自定义脚本，所以这里只需按实际存在
    的 py 文件重写站点条目即可。本函数可重复执行。
    """
    py_dir = os.path.join(os.path.dirname(dest_path), 'py')

    deployed = set()
    if os.path.isdir(py_dir):
        for name in sorted(os.listdir(py_dir)):
            if name.endswith('.py'):
                deployed.add('./py/' + name)
        print(f"✅ py 目录共有 {len(deployed)} 个爬虫脚本")
    else:
        print(f"⚠️ 爬虫目录不存在: {py_dir}")

    # 需要替换掉的失效内置采集源 -> 自定义 T3 爬虫
    replacements = {
        '咕噜': './py/咕噜咕噜.py',
        '橘汁': './py/橘汁.py',
        '漫国动漫': './py/动漫共和国.py',
        '师兄': './py/大师兄.py',
        '瓜子影视': './py/瓜子APP.py',
    }
    # 新增源（依次放在"橘汁"之后）
    new_sites = [
        {
            "key": "红果短剧",
            "name": "红果 • 短剧",
            "type": 3,
            "api": "./py/红果.py",
            "searchable": 1,
            "quickSearch": 1,
            "filterable": 1
        },
        {
            "key": "悠看影视",
            "name": "悠看 • 影视",
            "type": 3,
            "api": "./py/悠看影视.py",
            "searchable": 1,
            "quickSearch": 1,
            "filterable": 1
        },
        {
            "key": "花都影视",
            "name": "花都 • 影视",
            "type": 3,
            "api": "./py/花都影视.py",
            "searchable": 1,
            "quickSearch": 1,
            "filterable": 1
        },
    ]

    try:
        with open(dest_path, 'r', encoding='utf-8') as f:
            data = json.load(f)

        sites = data.setdefault('sites', [])
        changed = False

        for site in sites:
            target = replacements.get(site.get('key'))
            if target and target in deployed:
                if site.get('api') != target:
                    site['api'] = target
                    changed = True
                site.pop('ext', None)
                site['searchable'] = 1
                site['quickSearch'] = 1
                site['filterable'] = 1
                print(f"✅ 已替换源: {site.get('key')} -> {target}")

        # 从"橘汁"之后开始按 new_sites 顺序补齐缺失的新源（幂等）
        insert_at = next((i + 1 for i, s in enumerate(sites)
                          if s.get('key') == '橘汁'), 0)
        for new_site in new_sites:
            api = new_site['api']
            if any(s.get('api') == api for s in sites):
                if insert_at < len(sites) and sites[insert_at].get('api') == api:
                    insert_at += 1
                continue
            if api not in deployed:
                continue
            sites.insert(insert_at, new_site)
            insert_at += 1
            changed = True
            print(f"✅ 已新增源: {new_site['key']} -> {api}")

        if changed:
            with open(dest_path, 'w', encoding='utf-8') as f:
                json.dump(data, f, indent=4, ensure_ascii=False)
    except Exception as e:
        print(f"❌ 部署自定义爬虫出错: {str(e)}")
        raise


def merge_user_changes(dest_path):
    """把清理前快照里手动添加的内容补回新配置。

    以「上游 ZIP + 补丁」生成的新配置为基础（上游更新照常生效），
    只补回快照/源配置里有、而新配置里没有的站点与直播/解析项。
    站点按 key 判重（补丁会改 api，不能用整条内容判重）；
    直播/解析按名称判重，避免重复追加分组。可重复执行。
    """
    backup_path = os.getenv('USER_API_BACKUP', '/tmp/tvbox_user_backup/tvbox/api.json')
    src_path = os.getenv('SRC_FILE', './tvbox/api.json')
    try:
        with open(dest_path, 'r', encoding='utf-8') as f:
            data = json.load(f)

        snapshots = []
        for p in (backup_path, src_path):
            if not os.path.isfile(p):
                continue
            try:
                with open(p, 'r', encoding='utf-8') as f:
                    snapshots.append((p, json.load(f)))
            except Exception as e:
                print(f"⚠️ 跳过无法解析的快照 {p}: {e}")

        changed = False

        # 站点：按 key 判重
        sites = data.setdefault('sites', [])
        keys = {s.get('key') for s in sites if isinstance(s, dict)}
        for p, old in snapshots:
            for s in old.get('sites', []):
                if isinstance(s, dict) and s.get('key') and s['key'] not in keys:
                    sites.append(s)
                    keys.add(s['key'])
                    changed = True
                    print(f"✅ 保留手动添加的站点: {s['key']} (来自 {os.path.basename(p)})")

        # 直播/解析：按名称判重，只补整组缺失的项
        for attr in ('lives', 'parses'):
            cur = data.get(attr)
            if not isinstance(cur, list):
                continue
            def name_of(x):
                return x.get('name') or x.get('group') or x.get('title') if isinstance(x, dict) else None
            names = {name_of(x) for x in cur}
            for p, old in snapshots:
                oldlist = old.get(attr)
                if not isinstance(oldlist, list):
                    continue
                for item in oldlist:
                    n = name_of(item)
                    if n and n not in names:
                        cur.append(item)
                        names.add(n)
                        changed = True
                        print(f"✅ 保留手动添加的 {attr} 项: {n} (来自 {os.path.basename(p)})")

        if changed:
            with open(dest_path, 'w', encoding='utf-8') as f:
                json.dump(data, f, indent=4, ensure_ascii=False)
        else:
            print("ℹ️ 无需补回的手动内容")
    except Exception as e:
        print(f"❌ 合并手动内容出错: {str(e)}")
        raise


def modify_json(src_path):
    """修改niuber.json的更新时间"""
    try:
        # 读取源文件
        with open(src_path, 'r', encoding='utf-8') as f:
            data = json.load(f)
        # 确保data是一个包含数组的字典，并且数组非空
        if isinstance(data, dict) and isinstance(data.get('urls', []), list):
            # 获取数组的第一个元素（如果存在）
            if data['urls']:
                # 创建北京时间时区对象
                beijing_tz = pytz.timezone('Asia/Shanghai')
                # 获取当前北京时间
                beijing_time = datetime.now(beijing_tz)
                current_time = beijing_time.strftime('%Y-%m-%d %H:%M:%S')
                # 更新name属性，包括当前时间
                data['urls'][0]['name'] = f"🦅🦅更新于:{current_time}"

        # 将修改后的数据写回文件
        with open('niuber.json', 'w', encoding='utf-8') as file:
            json.dump(data, file, ensure_ascii=False, indent=4)

    except Exception as e:
        print(f"❌ 修改niuber.json出错: {str(e)}")
        raise
def addTX2api(src_path):
    # 要添加的配置项（就是你现在发的这个）
    new_item = {
        "key": "TX视频",
        "name": "TX｜视频",
        "type": 3,
        "api": "./js/drpy2.min.js",
        "ext": "./js/腾讯视频.js"
    }

    # 读取目标文件
    try:
        with open(src_path, 'r', encoding='utf-8') as f:
            data = json.load(f)
    except FileNotFoundError:
        data = []   # 如果文件不存在，初始化为空列表

    # 如果目标 JSON 是列表，直接 append
    if isinstance(data, list):
        data.append(new_item)
    elif isinstance(data, dict):
        # 如果是字典，可以以 key 为键存入，或放入某个字段
        data['sites'] = data.get('sites', []) + [new_item]

    # 写回文件
    with open(src_path, 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=4)

    print("已添加腾讯视频配置到目标 JSON")

if __name__ == "__main__":
    # 从环境变量读取路径（默认值用于本地测试）
    src_file = os.getenv('SRC_FILE', './tvbox/api.json')
    dest_file = os.getenv('DEST_FILE', './tvbox/TVBoxOSC/tvbox/api.json')
    #修改api.json 添加直播、解析、广告过滤
    modify_api(src_file, dest_file)

    #修复失效的采集源（一起影视 -> 可用 CMS 接口）
    replace_dead_source(dest_file)

    #按 py/ 里的自定义脚本重写 api.json 的站点条目
    apply_custom_spiders(dest_file)

    #把清理前快照里手动添加的站点/直播/解析补回来
    merge_user_changes(dest_file)

    #添加TX源
    #addTX2api(dest_file)
    
    jsonpath = os.getenv('JSON_FILE', './niuber.json')
    #修改niuber.json更新时间
    modify_json(jsonpath)
