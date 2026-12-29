# 自定义图标

当前版本使用 Grasshopper 的默认显示，不附带组件或标签页图标。组件目录中缺省的 `icon_path` 为 `null`。

后续可将自行绘制的透明 SVG 放在组件所在组的 `icon/` 目录，文件名与 `src/` 内的脚本同名。例如 `butterfly/src/BF_Face.py` 对应 `butterfly/icon/BF_Face.svg`。建议使用 `viewBox="0 0 24 24"`。

按[构建说明](../README.md)重新生成用户对象后，新放置的组件使用对应图标。已有画布保留保存时的图标设置。仓库的案例生成器在创建组件实例时清除图标覆盖，避免把工具栏位图复制进示例。
