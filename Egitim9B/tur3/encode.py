def encode(row):
    ms=row['messages']
    sysmsg=data['system']+(data['rules'] if row['profile'] else '')
    rendered=tok.apply_chat_template([dict(role='system',content=sysmsg)]+ms,tools=data['tools'][row['profile']] or None,tokenize=False,enable_thinking=False)
    start='<|im_start|>assistant\n<think>\n\n</think>\n\n'
    stop='<|im_end|>'
    encoded=tok(rendered,add_special_tokens=False,return_offsets_mapping=True)
    ids=encoded.input_ids
    labels=[-100]*len(ids)
    spans=[]
    pos=0
    while (idx:=rendered.find(start,pos))>=0:
        b=idx+len(start)
        pos=rendered.index(stop,b)+len(stop)
        spans.append((b,pos))
    assert len(spans)==1+sum('tool_calls' in m for m in ms)
    first=None
    for b,end in spans:
        indices=[i for i,(x,y) in enumerate(encoded.offset_mapping) if y>b and x<end]
        lo,hi=indices[0],indices[-1]+1
        if first is None:first=lo
        assert hi-lo>1 and ids[hi-1]==tok.eos_token_id
        labels[lo:hi]=ids[lo:hi]
    assert len(ids)<=2048
    return ids,labels,first,row['cat'].split('/')[0]
train=[encode(r) for r in data['train']]
test=[encode(r) for r in data['test']]
print('Eğitim',len(train),'Kontrol',len(test),'En uzun',max(len(r[0]) for r in train+test))

