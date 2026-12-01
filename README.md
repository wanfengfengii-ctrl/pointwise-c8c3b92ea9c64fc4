# 社区共绘教室

社区周末课堂的教师用底稿开课，学生练习落笔和分片看样。助教领取课堂的固定画面，离线圈出需要撤除的材料。重连交单后，教师可以把最新画面、先前领过的原画面和撤笔首执一起核对。

## 运行

使用 Python 3.11 标准库。在项目根目录运行。

```sh
python3 -B check_project.py
python3 -B -m lesson.http demo
python3 -B -m lesson.http serve --db classroom.sqlite3 --port 8765
```

回归入口由平台在物化项目时提供。演示在临时目录建库，在本机临时端口运行 HTTP 服务，按 `data/classroom.json` 重放一日课堂并输出实际画面、裁片、首执和结课件。`serve` 监听 `127.0.0.1`，使用指定的库持续提供课堂接口。底稿 `blank` 是 10×2 的空白工作区，`guide` 在 `(0,0)`、`(1,0)` 预置一笔引导线。

## HTTP

所有接口为 JSON `POST`，路径直接取表中的名称。请求体为对象，成功返回 JSON 对象及 HTTP 200。终端操作通过 `X-Terminal-Id` 提供终端号。手工发起请求可用 Python 标准库，也可在本项目中导入 `lesson.http.http_call`，传入本机服务地址、操作名、请求对象和可选的终端号。

| 路径 | 请求字段 | 返回 |
| --- | --- | --- |
| `/open` | `course_id`, `template_id` | 课程、底稿、原作 `work_id`、课程状态 |
| `/paint` | `work_id`, `stroke_id`, `cells`, `layer` | 正式笔迹、落笔格数和发布后的 `frame_id` |
| `/view` | `work_id` 或 `frame_id` | 画面号、课程和作品号、尺寸、裁片偏移和可见格 |
| `/select` | `selection_id`, `frame_id`, `rect` | 已登记原单。只传 `selection_id` 则读取本终端原单 |
| `/arrange` | `work_id`, `cut_x`, `dx`, `dy` | 左右片及其偏移、发布后的画面号 |
| `/copy` | `frame_id`, `demo_id` | 独立示范件号和初始画面号 |
| `/deliver` | `selection_id`, `frame_id`, `rect` | 固定首执，含原画面号、结果画面号、总格数和按裁片排列的实际分项 |
| `/receipt` | `course_id`, `selection_id` | `status` 为 `pending` 或 `completed`。后者附首执 |
| `/close` | `course_id` | 固定结课件，含已办明细和待交原单。重复调用读取原结课件 |

`/view` 加 `"claim": true` 并提供终端号即可领取返回的具体画面。用 `frame_id`、`"cached": true` 和同一终端号读领图缓存。两项标志各自使用。教师直接读图不登记终端领图。`/select` 和 `/deliver` 使用领图终端的身份，教师查执与终端是否正在连线无关。结课固定当时的明细，之后可凭原号继续办理待交原单，先前结课件保持原样。

终端离线时，在工作台用同一个工作库完成留单及读回。以下示例假定终端 `assistant` 已领画面 2。

```sh
python3 -B -m lesson.http local --db classroom.sqlite3 --terminal assistant view '{"frame_id":2}'
python3 -B -m lesson.http local --db classroom.sqlite3 --terminal assistant select '{"selection_id":"S","frame_id":2,"rect":[1,0,3,1]}'
python3 -B -m lesson.http local --db classroom.sqlite3 --terminal assistant select '{"selection_id":"S"}'
```

`cells` 是 `[x,y]` 格集合，重复格归并，原点在左上。`rect` 为 `[left,top,right,bottom]`，包含左上边，排除右下边，宽高须为正。矩形可以越出工作区，入选范围以原画面中的实际可见格为准。每格显示最高层，同层取较晚的正式笔迹，再按裁片号和片内格序稳定决胜。层次及位移是整数。一次原作安排在 `x=cut_x` 分片，裁线格划入右片，`dx`、`dy` 平移右片。安排后仍可在工作区原位置落笔。

复制使用固定画面里发布时的完整材料栈。原作与示范件分别保存和编辑。撤笔以原单在所领画面圈中的可见材料为准。若目标仍存续，撤去其当前落点上的材料。后来落笔、独立副本和原先被覆盖的材料保留，底层存续材料可在撤笔后显露。实际撤除和首执同时提交。同号同参返回首执，零撤除分项为空。失败后可按原参重投。

错误正文为 `{"error":"..."}`。字段格式、空笔、越界和非法安排为 400；当前终端未领取指定画面为 403；未知底稿、作品、画面、课程或圈选号为 404；笔号冲突、示范件号冲突、重复安排和原号换参为 409。拒绝整项操作，保留已有数据。底稿号、课程号、作品号、笔迹号、圈选号和终端号使用字母、数字、点、下划线、冒号或连字符，首字符为字母或数字。画面号为正整数。
