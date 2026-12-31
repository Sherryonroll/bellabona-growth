import test from 'node:test'
import assert from 'node:assert/strict'
import {pipeline} from '../app/static/js/pipeline.mjs'

test('review supersedes empty legacy rows and distinguishes professionals from buyers',()=>{
  const data={run:{state:'completed'},rows:[],engine:{rows:[],portfolio:{
    inventory:180,reviewed:55,professionals:8,qualified:0,automatic:66,potential:7}}}
  const view=pipeline(data)
  assert.deepEqual(view.values,[180,55,8,0])
  assert.match(view.labels[2],/roles/i)
  assert.match(view.note,/66/)
  assert.equal(pipeline({...data,synthetic:true}),null)
})
test('new city shows only its own matches',()=>{
  const view=pipeline({run:{},rows:[],engine:{rows:[{local:true,buyer:true},{local:false}]}})
  assert.deepEqual(view.values,[2,1,1,0])
  assert.equal(pipeline({run:null}),null)
})
test('original, non-engine research still works',()=>{
  assert.deepEqual(pipeline({run:{},rows:[{researched:true,values:{buyer:'Example'}}]}).values,[1,1,1,0])
})
