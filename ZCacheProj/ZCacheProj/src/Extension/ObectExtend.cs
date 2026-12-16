using System;
using System.Collections.Generic;
using System.Linq;
using System.Text;
using System.Threading.Tasks;

namespace ZCacheProj
{
    /// <summary>
    /// 字符串与对象反序列化扩展方法集合。
    /// </summary>
    public static class ObectExtend
    {
        /// <summary>
        /// 将 JSON 字符串按标准时间格式（yyyy-MM-dd HH:mm:ss）反序列化为指定泛型对象。
        /// </summary>
        /// <typeparam name="T">目标实体或值类型。</typeparam>
        /// <param name="jsonStr">JSON 格式字符串；为空或 null 时返回 default(T)。</param>
        /// <returns>反序列化后的实例。</returns>
        public static T ParseJson<T>(this string jsonStr)
        {
            return JsonUtils.DeserializeCustom<T>(jsonStr);
        }
    }
}
