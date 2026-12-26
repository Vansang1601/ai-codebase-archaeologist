// Next 15 passes config callbacks to its static export worker. A process worker
// serializes config as JSON. Match that behavior only for this local threaded build.
const {Worker,isMainThread}=require("node:worker_threads");
if (isMainThread && process.env.ARCHIE_LOCAL==="1") {
  const postMessage=Worker.prototype.postMessage;
  Worker.prototype.postMessage=function(message,...rest) {
    if (Array.isArray(message) && message[2]==="exportPages" && message[3]?.[0]?.nextConfig) {
      const task=message[3][0];
      const nextConfig=JSON.parse(JSON.stringify(task.nextConfig));
      message=[...message];
      message[3]=[{...task,nextConfig,options:{...task.options,nextConfig}}];
    }
    return postMessage.call(this,message,...rest);
  };
}
