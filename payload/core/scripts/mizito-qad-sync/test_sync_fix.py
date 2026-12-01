import importlib.util, pathlib, asyncio
p=pathlib.Path(__file__).with_name('SYNC-MIZITO-QAD.py')
s=importlib.util.spec_from_file_location('payesta_sync',p)
m=importlib.util.module_from_spec(s);s.loader.exec_module(m)
items=[{'_id':f'p{i}', 'title':f'پروژه {i}'} for i in range(133)]
assert len(m.get_projects({'data':{'projects':items}}))==133
assert len(m.get_projects({'data':items}))==133
assert m._pagination_incomplete({'has_more':True},133)
assert m._pagination_incomplete({'total':140},133)
assert not m._pagination_incomplete({'count':133},133)
async def exercise():
    original=m.call
    async def fake(session,name,args=None):
        if name=='payesta_data_info':
            return {'buffer_id':'abc','tool':'mizito_list_projects', 'arrays':[{'path':'projects','stored_length':133}], 'upstream_metadata':{'count':133}}
        if name=='payesta_data_page':
            offset=args['offset']; count=min(25,133-offset)
            return {'buffer_id':'abc','stored_records':133,'offset':offset,'records':items[offset:offset+count]}
        raise ValueError(name)
    m.call=fake
    projects,meta=await m.get_projects_via_gateway(None,{'stored':True,'buffer_id':'abc'})
    assert len(projects)==133 and projects[0]['name']=='پروژه 0' and meta['local_count']==133
    m.call=original
asyncio.run(exercise())
print('PASS: 133 paged projects, direct nested format, completeness guard')
