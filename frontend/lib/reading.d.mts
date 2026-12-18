export function planReading(paths:string[],groups:string[][],budget:number,pinned?:number):{
  files:string[]; k:number; feasible:boolean; minimum:number; exact:boolean;
  score:number; total:number; baseline:number; missing:string[][];
};
export function overlaps(ref:{path:string;line_start:number;line_end?:number},path:string,first:number,last:number):boolean;
