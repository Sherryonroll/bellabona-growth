// Opt-in attended regression. Same visible browser and login as the normal launcher.
const run=require('../tools/growth.cjs')
const assert=require('node:assert/strict')
run('show',async (page,context)=>{
  const failures=[]
  context.on('page',()=>failures.push('unexpected page'))
  page.on('pageerror',err=>failures.push(err.message))
  await require('./markets.cjs')(page)
  await require('./orders.cjs')(page)
  assert.deepEqual(failures,[])
  assert.equal(context.pages().length,1)
  await page.close()
}).catch(e=>{console.error(e.stack.slice(0,440));process.exitCode=1})
