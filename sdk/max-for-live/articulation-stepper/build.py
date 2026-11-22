"""Build an editable patch and an unfrozen MIDI-effect container. Python stdlib only.

Container layout verified against the installed Live 12 Max MIDI Effect template.
No factory patch code or media is copied into this project.
"""
import json
import struct
from pathlib import Path

ROOT = Path(__file__).resolve().parent
boxes, lines, parameters = [], [], {}

def box(id, cls, rect, **kw):
    b = dict(id=id, maxclass=cls, patching_rect=rect, **kw)
    boxes.append({'box': b})
    return b

def wire(src, out, dst, inlet=0):
    lines.append({'patchline': {'source': [src,out], 'destination': [dst,inlet]}})

def label(id, text, x, y, w, size=11):
    box(id,'comment',[x,y,w,18],text=text,fontsize=size,presentation=1,
        presentation_rect=[x,y,w,18])

def control(key, title, x, y, initial, lo=0, hi=127, items=None):
    label(key+'-label',title,x,y,145)
    attr = dict(parameter_longname=title,parameter_shortname=title,
                parameter_type=2 if items else 1,parameter_mmin=lo,parameter_mmax=hi,
                parameter_initial=[initial],parameter_initial_enable=1)
    if items:
        attr['parameter_enum']=items
    b = box(key, 'live.menu' if items else 'live.numbox', [x,y+18,145,20],
        varname=key, parameter_enable=1, numinlets=1, numoutlets=3 if items else 2,
        outlettype=['', '', 'float'] if items else ['', 'float'],
        presentation=1,presentation_rect=[x,y+18,145,20],
        saved_attribute_attributes={'valueof':attr})
    if items: b['items']=items
    parameters[key]=[title,title,0]
    box(key+'-msg','newobj',[x,250+len(parameters)*25,190,22],text='prepend config '+key)
    wire(key,0,key+'-msg'); wire(key+'-msg',0,'engine')

label('title','ARTICULATION STEPPER',10,5,230,15)
label('subtitle','Direction selects one of three playing styles',250,5,330)
box('state','live.menu',[10,30,210,24],varname='articulation',parameter_enable=1,
    numinlets=1,numoutlets=3,outlettype=['','','float'],
    presentation=1,presentation_rect=[10,30,210,24],items=['Legato','Staccato','Pizzicato'],
    saved_attribute_attributes={'valueof':dict(parameter_longname='Articulation',
      parameter_shortname='Articulation',parameter_type=2,parameter_enum=['Legato','Staccato','Pizzicato'],
      parameter_mmin=0,parameter_mmax=2,parameter_initial=[0],parameter_initial_enable=1)})
parameters['state']=['Articulation','Articulation',0]
box('select-msg','newobj',[20,210,100,22],text='prepend select')
wire('state',0,'select-msg'); wire('select-msg',0,'engine'); wire('engine',1,'state')
for i,(name,text) in enumerate([('previous','Previous'),('next','Next'),('send','Send'),('flush','Release')]):
    x=235+i*80
    box(name,'textbutton',[x,30,72,24],text=text,numinlets=1,numoutlets=3,
        outlettype=['','','int'],mode=0,outputmode=1,presentation=1,presentation_rect=[x,30,72,24],parameter_enable=0)
    box(name+'-command','message',[x,210,72,22],text=name)
    wire(name,0,name+'-command'); wire(name+'-command',0,'engine')

control('inputcc','Encoder CC',10,62,20)
control('inputchannel','Input ch (0 = any)',165,62,0,0,16)
control('format','Relative format',320,62,0,0,3,['Binary offset',"2s complement",'Signed bit 1','Signed bit 2'])
control('invert','Reverse direction',475,62,0,0,1)
control('outputmode','Output mode',630,62,0,0,1,['Keyswitch','CC'])
control('legato','Legato note / CC value',10,108,24)
control('staccato','Staccato note / CC value',165,108,25)
control('pizzicato','Pizzicato note / CC value',320,108,26)
control('outputcc','Output CC',475,108,32)
control('outputchannel','Output channel',630,108,1,1,16)
control('throttle','Min step interval (ms)',790,12,0,0,1000)
control('duration','Keyswitch length (ms)',790,62,30,1,2000)
control('velocity','Keyswitch velocity',790,108,100,1,127)
label('monitor','No incoming CC yet',10,149,330)
label('hint','Values are MIDI numbers. Configure for your instrument; press Send after loading.',345,149,600)
box('midi-in','newobj',[10,720,55,22],text='midiin')
box('engine','newobj',[240,750,220,22],text='js articulation_stepper.js',numinlets=1,numoutlets=3)
box('midi-out','newobj',[240,800,60,22],text='midiout')
box('live-ready','newobj',[550,720,90,22],text='live.thisdevice')
box('defer','newobj',[550,750,60,22],text='deferlow')
box('ready','message',[550,780,60,22],text='ready')
wire('midi-in',0,'engine'); wire('engine',0,'midi-out'); wire('engine',2,'monitor')
wire('live-ready',0,'defer'); wire('defer',0,'ready'); wire('ready',0,'engine')
parameters['parameterbanks']={}
parameters['inherited_shortname']=1
patch={'patcher':dict(fileversion=1,appversion=dict(major=8,minor=6,revision=0,architecture='x64',modernui=1),
    classnamespace='box',rect=[50,50,980,880],openrect=[0,0,950,169],openinpresentation=1,
    devicewidth=950,default_fontsize=11,default_fontname='Arial',boxes=boxes,lines=lines,
    parameters=parameters,dependency_cache=[dict(name='articulation_stepper.js',bootpath='.',
      patcherrelativepath='.',type='TEXT',implicit=1)],
    project=dict(version=1,creationdate=0,modificationdate=0,viewrect=[0,0,300,500],
      autoorganize=1,hideprojectwindow=1,showdependencies=1,autolocalize=0,
      contents={'patchers':{}},layout={},searchpath={},detailsvisible=0,
      amxdtype=1835887981,readonly=0,devpathtype=0,devpath='.',sortmode=0,viewmode=0),autosave=0)}
# Use Max's native box ID and port metadata conventions in the device container.
# The standalone JS harness can load with symbolic IDs, but Live's MaxPlug loader
# must also be tested; JSON validity alone does not establish host compatibility.
box_ids = {item['box']['id']: f'obj-{i+1}' for i,item in enumerate(boxes)}
for item in boxes:
    b=item['box']
    b['id']=box_ids[b['id']]
    if b['maxclass']=='comment':
        b.update(numinlets=1,numoutlets=0)
    elif b['maxclass']=='message':
        b.update(numinlets=2,numoutlets=1,outlettype=[''])
    elif b['maxclass']=='newobj':
        text=b['text']
        if text=='midiin': b.update(numinlets=1,numoutlets=1,outlettype=['int'])
        elif text=='midiout': b.update(numinlets=1,numoutlets=0)
        elif text=='live.thisdevice': b.update(numinlets=1,numoutlets=3,outlettype=['bang','int','int'])
        elif text.startswith('js '): b.update(numinlets=1,numoutlets=3,outlettype=['','',''])
        else: b.update(numinlets=1,numoutlets=1,outlettype=[''])
for item in lines:
    line=item['patchline']
    for end in ('source','destination'): line[end][0]=box_ids[line[end][0]]
patch['patcher']['parameters']={box_ids.get(k,k): v for k,v in parameters.items()}
payload=(json.dumps(patch,indent=2)+'\n').encode('utf-8')
(ROOT/'Articulation Stepper.maxpat').write_bytes(payload)
payload+=b'\0'
header=b'ampf'+struct.pack('<I',4)+b'mmmmmeta'+struct.pack('<II',4,0)+b'ptch'+struct.pack('<I',len(payload))
(ROOT/'Articulation Stepper.amxd').write_bytes(header+payload)
print('Built Articulation Stepper.maxpat and Articulation Stepper.amxd')

# Isolated Max harness: prints bytes, never connects to a physical MIDI port.
test_boxes=[{'box':dict(id='engine',maxclass='newobj',patching_rect=[30,280,230,22],
                       text='js articulation_stepper.js',numinlets=1,numoutlets=3)},
 {'box':dict(id='print',maxclass='newobj',patching_rect=[30,330,190,22],text='print Stepper-MIDI')},
 {'box':dict(id='state',maxclass='newobj',patching_rect=[240,330,190,22],text='print Stepper-State')},
 {'box':dict(id='monitor',maxclass='newobj',patching_rect=[450,330,190,22],text='print Stepper-Input')}]
test_lines=[]
for i,(caption,command) in enumerate([
 ('1. Initialize (silent)', 'ready'),
 ('2. Use CC output', 'config outputmode 1'),
 ('3. Clockwise: 65', '176, 20, 65'),
 ('4. Anticlockwise: 63', '176, 20, 63'),
 ('5. Resend current state', 'send'),
 ('6. Use keyswitch output', 'config outputmode 0'),
 ('7. Release generated note', 'flush')]):
    test_boxes.extend([
      {'box':dict(id=f'label-{i}',maxclass='comment',patching_rect=[30,15+i*34,240,22],text=caption)},
      {'box':dict(id=f'command-{i}',maxclass='message',patching_rect=[280,15+i*34,200,22],text=command)}])
    test_lines.append({'patchline':dict(source=[f'command-{i}',0],destination=['engine',0])})
for i,target in enumerate(['print','state','monitor']):
    test_lines.append({'patchline':dict(source=['engine',i],destination=[target,0])})
(ROOT/'Stepper Test.maxpat').write_text(json.dumps({'patcher':dict(fileversion=1,
    rect=[50,50,680,400],boxes=test_boxes,lines=test_lines)},indent=2),encoding='utf-8')
