"""Builds linux-node-doctor.json. Edit here, run `python3 grafana/build_dashboard.py`, commit both."""
import json
DS={"type":"prometheus","uid":"${datasource}"}
pid=[0]
def nid():
    pid[0]+=1; return pid[0]
def tgt(expr,legend="",ref="A",instant=False):
    t={"datasource":DS,"expr":expr,"legendFormat":legend,"refId":ref}
    if instant: t.update({"instant":True,"range":False})
    return t
SEL='{instance=~"$instance"}'
def stat(title,expr,x,y,w=3,h=4,unit="none",thresholds=None,mappings=None,decimals=None,desc="",color_mode="background"):
    d={"id":nid(),"type":"stat","title":title,"description":desc,"datasource":DS,"gridPos":{"x":x,"y":y,"w":w,"h":h},
       "targets":[tgt(expr)],
       "options":{"reduceOptions":{"calcs":["lastNotNull"],"fields":"","values":False},"colorMode":color_mode,"graphMode":"none","justifyMode":"center","textMode":"value","orientation":"auto","wideLayout":True},
       "fieldConfig":{"defaults":{"unit":unit,"thresholds":{"mode":"absolute","steps":thresholds or [{"color":"green","value":None}]},"mappings":mappings or [],"color":{"mode":"thresholds"}},"overrides":[]}}
    if decimals is not None: d["fieldConfig"]["defaults"]["decimals"]=decimals
    return d
def ts(title,targets,x,y,w=12,h=8,unit="none",thresholds=None,stack=False,desc="",fill=12,overrides=None,minv=None,maxv=None,softmin=True):
    custom={"drawStyle":"line","lineWidth":2,"fillOpacity":fill,"gradientMode":"opacity","showPoints":"never","spanNulls":True,
            "stacking":{"mode":"normal" if stack else "none","group":"A"},
            "thresholdsStyle":{"mode":"dashed" if thresholds else "off"}}
    if softmin: custom["axisSoftMin"]=0
    d={"id":nid(),"type":"timeseries","title":title,"description":desc,"datasource":DS,"gridPos":{"x":x,"y":y,"w":w,"h":h},"targets":targets,
       "options":{"legend":{"displayMode":"list","placement":"bottom","showLegend":True},"tooltip":{"mode":"multi","sort":"desc"}},
       "fieldConfig":{"defaults":{"unit":unit,"custom":custom,"color":{"mode":"palette-classic"},
                     "thresholds":{"mode":"absolute","steps":thresholds or [{"color":"green","value":None}]}},"overrides":overrides or []}}
    if minv is not None: d["fieldConfig"]["defaults"]["min"]=minv
    if maxv is not None: d["fieldConfig"]["defaults"]["max"]=maxv
    return d
def row(title,y): return {"id":nid(),"type":"row","title":title,"collapsed":False,"gridPos":{"x":0,"y":y,"w":24,"h":1},"panels":[]}
G,Y,R,O,B="green","yellow","red","orange","blue"
P=[]
P.append(row("Health now",0))
P.append(stat("Health",f"min(node_doctor_healthy{SEL})",0,1,desc="Healthy when no check is failing.",
    mappings=[{"type":"value","options":{"1":{"text":"HEALTHY","color":G},"0":{"text":"PROBLEM","color":R}}}],
    thresholds=[{"color":R,"value":None},{"color":G,"value":1}]))
P.append(stat("Score",f"min(node_doctor_score{SEL})",3,1,thresholds=[{"color":R,"value":None},{"color":Y,"value":60},{"color":G,"value":90}],desc="0 to 100"))
P.append(stat("Ledgers behind",f"max(node_doctor_ledger_lag{SEL})",6,1,thresholds=[{"color":G,"value":None},{"color":O,"value":1},{"color":Y,"value":11},{"color":R,"value":61}],desc="0 = in sync. Over 10 is out of sync, over 60 failing."))
P.append(stat("Uptime 24 h",f"min(node_doctor_uptime_24h_percent{SEL})",9,1,unit="percent",decimals=2,thresholds=[{"color":R,"value":None},{"color":Y,"value":95},{"color":G,"value":99}]))
P.append(stat("Peers in",f'sum(node_doctor_peers{{instance=~"$instance",direction="in"}})',12,1,thresholds=[{"color":Y,"value":None},{"color":G,"value":1}],desc="0 incoming usually means ports 31400-31409 are not forwarded.",color_mode="value"))
P.append(stat("Peers out",f'sum(node_doctor_peers{{instance=~"$instance",direction="out"}})',15,1,thresholds=[{"color":R,"value":None},{"color":G,"value":1}],color_mode="value"))
P.append(stat("Validators agree",f'sum(node_doctor_quorum_validators{{instance=~"$instance",state="agree"}})',18,1,thresholds=[{"color":R,"value":None},{"color":Y,"value":1},{"color":G,"value":2}],desc="Validators in this node's quorum set that agree.",color_mode="value"))
P.append(stat("Clock",f"min(node_doctor_clock_synced{SEL})",21,1,mappings=[{"type":"value","options":{"1":{"text":"SYNCED","color":G},"0":{"text":"DRIFTING","color":R}}}],thresholds=[{"color":R,"value":None},{"color":G,"value":1}]))
P.append(row("Sync",5))
P.append(ts("Ledgers behind the network",[tgt(f"node_doctor_ledger_lag{SEL}","{{instance}}")],0,6,w=12,
    thresholds=[{"color":G,"value":None},{"color":Y,"value":10},{"color":R,"value":60}],desc="Dashed lines: 10 (out of sync) and 60 (failing)."))
P.append({"id":nid(),"type":"state-timeline","title":"Checks","datasource":DS,"gridPos":{"x":12,"y":6,"w":12,"h":8},
    "targets":[tgt(f'max by (check) (node_doctor_check_status{SEL})',"{{check}}")],
    "options":{"showValue":"never","rowHeight":0.8,"mergeValues":True,"alignValue":"left","legend":{"showLegend":False},"tooltip":{"mode":"single"}},
    "fieldConfig":{"defaults":{"color":{"mode":"thresholds"},"thresholds":{"mode":"absolute","steps":[{"color":G,"value":None},{"color":Y,"value":1},{"color":R,"value":2},{"color":"#7a8699","value":3}]},
        "mappings":[{"type":"value","options":{"0":{"text":"OK"},"1":{"text":"WARN"},"2":{"text":"FAIL"},"3":{"text":"unknown"}}}],"custom":{"fillOpacity":85,"lineWidth":0}},"overrides":[]}})
P.append(ts("Ledger: node vs network",[tgt(f'node_doctor_ledger{{instance=~"$instance",source="node"}}',"node {{instance}}"),tgt(f'node_doctor_ledger{{instance=~"$instance",source="network"}}',"network","B")],0,14,w=12,fill=0,softmin=False,
    desc="The two lines should lie on top of each other."))
P.append(ts("Score",[tgt(f"node_doctor_score{SEL}","{{instance}}")],12,14,w=12,minv=0,maxv=100,thresholds=[{"color":R,"value":None},{"color":Y,"value":60},{"color":G,"value":90}]))
P.append(row("Network and consensus",22))
P.append(ts("Peer connections",[tgt(f'node_doctor_peers{{instance=~"$instance",direction="in"}}',"in"),tgt(f'node_doctor_peers{{instance=~"$instance",direction="out"}}',"out","B")],0,23,w=8,stack=True))
P.append(ts("Quorum validators",[tgt(f'sum by (state) (node_doctor_quorum_validators{SEL})',"{{state}}")],8,23,w=8,stack=True,fill=55,
    overrides=[{"matcher":{"id":"byName","options":n},"properties":[{"id":"color","value":{"mode":"fixed","fixedColor":c}}]} for n,c in (("agree",G),("missing",Y),("delayed",O),("disagree",R))]))
P.append(ts("Behind quorum",[tgt(f"node_doctor_quorum_lag_milliseconds{SEL}","{{instance}}")],16,23,w=8,unit="ms"))
P.append(row("Node container and machine",31))
P.append(ts("Ledger apply time",[tgt(f"node_doctor_ledger_apply_milliseconds{SEL}","{{instance}}")],0,32,w=8,unit="ms",desc="Median time to apply one ledger. Rising values mean the machine is struggling."))
P.append(ts("Container CPU and memory",[tgt(f"node_doctor_container_cpu_percent{SEL}","CPU"),tgt(f"node_doctor_container_memory_percent{SEL}","memory","B")],8,32,w=8,unit="percent",minv=0))
P.append({"id":nid(),"type":"bargauge","title":"Disk used","datasource":DS,"gridPos":{"x":16,"y":32,"w":8,"h":8},
    "targets":[tgt(f"max by (path) (node_doctor_disk_used_percent{SEL})","{{path}}",instant=True)],
    "options":{"orientation":"horizontal","displayMode":"gradient","showUnfilled":True,"valueMode":"color","text":{"titleSize":13,"valueSize":18},"minVizHeight":16,"maxVizHeight":28,"reduceOptions":{"calcs":["lastNotNull"],"fields":"","values":False}},
    "fieldConfig":{"defaults":{"unit":"percent","min":0,"max":100,"color":{"mode":"thresholds"},"thresholds":{"mode":"absolute","steps":[{"color":G,"value":None},{"color":Y,"value":85},{"color":R,"value":95}]}},"overrides":[]}})
P.append(stat("Container restarts",f"max(node_doctor_container_restarts{SEL})",0,40,w=5,thresholds=[{"color":G,"value":None},{"color":Y,"value":1},{"color":R,"value":5}],color_mode="value"))
P.append(stat("History publish failures",f"max(node_doctor_history_publish_failures{SEL})",5,40,w=5,thresholds=[{"color":G,"value":None},{"color":R,"value":1}],color_mode="value"))
P.append(stat("Protocol upgrade",
    f'min(node_doctor_protocol{{instance=~"$instance",source="node_supported"}}) - max(node_doctor_protocol{{instance=~"$instance",source="network"}})',10,40,w=5,
    desc="READY when every node supports the protocol the Pi network runs. UPDATE NODE means a node can't follow the network.",
    mappings=[{"type":"range","options":{"from":0,"to":1000,"result":{"text":"READY","color":G}}},{"type":"range","options":{"from":-1000,"to":-0.5,"result":{"text":"UPDATE NODE","color":R}}}],
    thresholds=[{"color":R,"value":None},{"color":G,"value":0}]))
P.append(stat("Upgrade vote",f"max(node_doctor_upgrade_pending{SEL})",15,40,w=4,mappings=[{"type":"value","options":{"0":{"text":"none"},"1":{"text":"YES"}}}],thresholds=[{"color":G,"value":None},{"color":B,"value":1}],color_mode="value",
    desc="This node itself has a protocol upgrade vote armed. Usually none on a non-validator node."))
P.append(stat("Last check",f"time() - max(node_doctor_last_check_timestamp_seconds{SEL})",19,40,w=5,unit="s",decimals=0,thresholds=[{"color":G,"value":None},{"color":Y,"value":600},{"color":R,"value":1800}],desc="Seconds since Node Doctor last checked. Large = Node Doctor itself stopped.",color_mode="value"))
dash={"title":"Linux Node Doctor","uid":"linux-node-doctor","description":"Pi Node health from Linux Node Doctor's /metrics. Read-only.","tags":["pi-node","linux-node-doctor"],
 "timezone":"browser","schemaVersion":39,"version":1,"refresh":"30s","time":{"from":"now-24h","to":"now"},"editable":True,"graphTooltip":1,
 "links":[{"title":"Linux Node Doctor","url":"https://github.com/Nexus-PVE/node-doctor","type":"link","targetBlank":True,"icon":"external link"}],
 "templating":{"list":[{"name":"datasource","label":"Prometheus","type":"datasource","query":"prometheus","current":{},"hide":0},
   {"name":"instance","label":"Node","type":"query","datasource":DS,"query":{"query":"label_values(node_doctor_info, instance)","refId":"I"},"definition":"label_values(node_doctor_info, instance)","includeAll":True,"multi":True,"current":{"text":"All","value":"$__all"},"refresh":2,"sort":1,"hide":0}]},
 "panels":P,"annotations":{"list":[]}}
json.dump(dash,open(__import__('pathlib').Path(__file__).with_name('linux-node-doctor.json'),'w'),indent=2)
print(len(P))
