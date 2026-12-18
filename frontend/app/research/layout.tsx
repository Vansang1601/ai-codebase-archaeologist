import {notFound} from "next/navigation";
import type {ReactNode} from "react";
export default function InternalTools({children}:{children:ReactNode}){
  if(process.env.ENABLE_INTERNAL_TOOLS!=="1")notFound();
  return children;
}
